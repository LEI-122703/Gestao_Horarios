"""Auditoria integrada de leitura da Fase 5. Não cria dados no Fuseki."""
import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .autenticacao import Contas, NaoAutenticado, NaoAutorizado
    from .cliente_fuseki import FusekiClient
    from .servicos_autorizados import ServicosAutorizados
    from .publicar_avaliacoes_fuseki import diagnose, RUN_PREFIX
    from .importar_fuseki import verify as verify_snapshot
    from .motor_regras import ADS, version_iri, path
else:
    from autenticacao import Contas, NaoAutenticado, NaoAutorizado
    from cliente_fuseki import FusekiClient
    from servicos_autorizados import ServicosAutorizados
    from publicar_avaliacoes_fuseki import diagnose, RUN_PREFIX
    from importar_fuseki import verify as verify_snapshot
    from motor_regras import ADS, version_iri, path


class ReadOnly:
    """Expor apenas SELECT/ASK; contar pedidos e recusar qualquer escrita."""
    allow_update = False

    def __init__(self, source):
        self.source = source
        self.reads = 0
        self.writes = 0

    def select(self, query):
        self.reads += 1
        return self.source.select(query)

    def ask(self, query):
        self.reads += 1
        return self.source.ask(query)

    def update(self, *args):
        self.writes += 1
        raise AssertionError('Escrita proibida durante a auditoria.')

    upload = update


def require(condition, label):
    if not condition:
        raise ValueError('Referência divergente: ' + label)


def audit(source, versions, runs, *, schedules):
    """Referências fornecidas pelo operador de teste, nunca por um cliente web.

    versions: {IRI: total}; runs: {IRI: (revisão, limite, IRI versão, contagens R02)}.
    O histórico e as configurações são lidos sem os pacotes locais 4F.
    """
    ro = ReadOnly(source)
    denials = 0

    def deny(call, error, *, before_read=False):
        nonlocal denials
        before = ro.reads
        try:
            call()
        except error:
            denials += 1
            require(not before_read or ro.reads == before, 'recusa antes da consulta')
        else:
            raise ValueError('Operação que deveria ter sido recusada.')

    with TemporaryDirectory(prefix='ads-5f-') as tmp:
        root = Path(tmp) / 'avaliacoes'
        accounts = Contas(Path(tmp) / 'contas.sqlite3')
        password = secrets.token_urlsafe(24)
        accounts.bootstrap('audit-admin', password)
        admin = accounts.login('audit-admin', password)
        accounts.criar(admin, 'audit-reader', password, ['utilizador'])
        accounts.criar(admin, 'audit-manager', password, ['responsavel_horarios'])
        reader = accounts.login('audit-reader', password)
        manager = accounts.login('audit-manager', password)
        service = ServicosAutorizados(accounts, ro, avaliacoes_root=root)

        deny(lambda: service.consultar(None, 'horarios'), NaoAutenticado, before_read=True)
        deny(lambda: service.consultar(admin, 'horarios'), NaoAutorizado, before_read=True)
        deny(lambda: service.registar_configuracao(reader, {}, anterior_sha256=None), NaoAutorizado, before_read=True)
        deny(lambda: service.avaliar_publicar(reader, next(iter(versions)), revisao=1), NaoAutorizado, before_read=True)
        require(service.consultar(reader, 'horarios', limite=1, total=True)['total'] == schedules, 'horários')
        require(service.consultar(reader, 'versoes', limite=1, total=True)['total'] == len(versions), 'versões')

        for version, total in versions.items():
            filters = {'versao': version}
            page = service.consultar(reader, 'aulas', filtros=filters, limite=1, total=True)
            require(page['total'] == total and len(page['itens']) == 1, 'aulas por versão')
            aula = page['itens'][0]['id']
            if total > 1:
                second = service.consultar(reader, 'aulas', filtros=filters, pagina=2, limite=1)
                require(page['tem_seguinte'] and len(second['itens']) == 1 and second['itens'][0]['id'] != aula, 'paginação')
            deny(lambda: service.atualizar_aula(reader, version, aula, etag='0'*64, alteracoes={'inicio':'14:00','fim':'15:30'}), NaoAutorizado)
            deny(lambda: service.atualizar_aula(manager, version, aula, etag='0'*64, alteracoes={'docentes':[]}), NaoAutorizado)

        expected_revisions = {revision: limit for revision, limit, _, _ in runs.values()}
        configs = service.configuracoes(manager, limite=200)
        require(not configs['tem_seguinte'] and all(r['publicada'] for r in configs['itens']), 'revisões publicadas')
        require({r['revisao']:r['configuracao']['limite_duracao'] for r in configs['itens']} == expected_revisions, 'parâmetros das revisões')
        history = service.historico_avaliacoes(reader, limite=200)
        entries = {r['execucao']:r for r in history['itens']}
        require(set(entries) == set(runs) and not history['tem_seguinte'], 'histórico')
        counts = {}
        for run, (revision, limit, version, states) in runs.items():
            entry = entries[run]
            require(entry['revisao'] == revision and entry['referencia']['versao'] == version, 'âmbito e revisão da avaliação')
            require(service.resultados_avaliacao(reader, run)['regras'] == {'R02':states}, 'resultados R02')
            counts[run] = states['Violação']
            found = set()
            for i in range(1, min(2, states['Violação'])+1):
                rows = service.violacoes_avaliacao(reader, run, pagina=i, limite=1)['itens']
                require(len(rows) == 1 and rows[0]['resultado'] not in found, 'paginação de violações')
                found.add(rows[0]['resultado'])
                evidence = rows[0]['evidencia']
                require(evidence['regra'] == 'R02' and evidence['estado'] == 'Violação' and evidence['evidencia']['limite_minutos'] == limit and evidence['aulas'], 'evidências R02')
                for aula in evidence['aulas']:
                    require(ro.ask(f'PREFIX ads: <{ADS}> ASK {{ {version_iri(aula).n3()} {path("pertenceAVersao")} {version_iri(version).n3()} . }}'), 'aula da violação na versão')
        registration = diagnose(ro)
        require(not registration['em_falta'] and not registration['nao_registados'] and len(registration['publicados']) == len(runs) and registration['revisoes'] == len(expected_revisions), 'registo RDF')
        accounts.atualizar(admin, 'audit-reader', ativo=False)
        deny(lambda: service.consultar(reader, 'horarios'), NaoAutenticado, before_read=True)
        deny(lambda: service.historico_avaliacoes(reader), NaoAutenticado, before_read=True)
        require(ro.writes == 0 and not root.exists(), 'ausência de escritas e pacotes locais')
        return {'horarios':schedules, 'versoes':len(versions), 'aulas':sum(versions.values()), 'revisoes':len(expected_revisions), 'avaliacoes':len(runs), 'violacoes_r02':counts, 'operacoes_recusadas':denials, 'grafos_em_falta':0, 'grafos_nao_registados':0, 'tentativas_escrita_fuseki':ro.writes, 'contas':'temporarias e sinteticas'}


def main():
    versions = {str(ADS['versaohorario-csv-iscte-2022-2023-'+s+'-original']):n for s,n in [('s1',25849),('s2',33),('indeterminado',137)]}
    v = next(iter(versions))
    runs = {RUN_PREFIX+'r02-180':(1,180,v,{'Conforme':34303,'Violação':1228,'Indeterminado':59,'Não aplicável':0}),
            RUN_PREFIX+'r02-240':(2,240,v,{'Conforme':34656,'Violação':875,'Indeterminado':59,'Não aplicável':0})}
    report = audit(FusekiClient(), versions, runs, schedules=3)
    verify_snapshot()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print('Fase 5: integração de leitura, permissões e histórico confirmados; sem escritas no Fuseki.')


if __name__ == '__main__':
    main()
