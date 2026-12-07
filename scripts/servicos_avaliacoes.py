"""5E: authenticated configuration and evaluation services, no client paths.
Single application process / operator; immutable originals and submitted variants.
"""
from pathlib import Path
from threading import RLock
from uuid import uuid4
from hashlib import sha256
import json
if __package__:
    from . import avaliacoes_versionadas as a, publicar_avaliacoes_fuseki as p
    from .permissoes import Acao
    from .autenticacao import NaoAutorizado
    from .servicos_diferencas import compare, root
    from .servicos_ciclo_versoes import AUD, REG, PROPOSTA, VIGOR, ARQUIVADA
else:
    import avaliacoes_versionadas as a
    import publicar_avaliacoes_fuseki as p
    from permissoes import Acao
    from autenticacao import NaoAutorizado
    from servicos_diferencas import compare, root
    from servicos_ciclo_versoes import AUD, REG, PROPOSTA, VIGOR, ARQUIVADA

LOCK = RLock()


class AuditoriaIncerta(RuntimeError):
    """A operação pode estar concluída; consultar estado, nunca repetir automaticamente."""


def bounds(pagina, limite):
    if type(pagina) is not int or not 1 <= pagina <= 100000 or type(limite) is not int or not 1 <= limite <= 200:
        raise ValueError('Página (1–100000) ou limite (1–200) inválido.')
    return (pagina-1)*limite


def page(items, pagina, limite):
    start=bounds(pagina,limite)
    return {'pagina':pagina,'limite':limite,'tem_seguinte':len(items)>start+limite,
            'itens':items[start:start+limite]}


class Avaliacoes:
    def __init__(self, contas, source, *, root=None, catalog=None):
        self.contas=contas; self.source=source
        # Paths are server-only dependencies, never parameters of service methods.
        self.root=Path(root) if root is not None else a.m.ROOT/'tmp/4f'
        self.catalog=Path(catalog) if catalog is not None else a.m.ROOT/'data/sample/salas.csv'

    def _history(self, *, write=False):
        entries, published=p.read_registry(self.source)
        p.check_graphs(self.source,entries)
        local=a.history(self.root/'configuracoes')
        p.compatible(published,local)
        if write and len(local)<len(published):
            raise ValueError('Histórico local incompleto; recuperar revisões publicadas antes de escrever.')
        return entries, local if len(local)>=len(published) else published, len(published)

    def _audit(self, actor, action, resource, result):
        with self.contas.db(write=True) as db:
            self.contas.audit(db,actor,action,resource,result)

    def configuracoes(self, token, *, pagina=1, limite=50):
        self.contas.exigir(token,Acao.CONSULTAR); bounds(pagina,limite)
        with LOCK:
            _, rows, n=self._history()
            return page([dict(r,publicada=r['revisao']<=n) for r in rows],pagina,limite)

    def registar_configuracao(self, token, config, *, anterior_sha256):
        actor=self.contas.exigir(token,Acao.CONFIGURAR).pessoa
        # Copy JSON only; cap size and reject non-JSON values before accessing storage.
        if not isinstance(config,dict) or any(not isinstance(k,str) for k in config):
            raise ValueError('Configuração inválida.')
        raw=a.canonical(config)
        if len(raw.encode('utf-8'))>65536: raise ValueError('Configuração demasiado grande.')
        config=json.loads(raw); a.validate_config(config)
        with LOCK:
            _,rows,_=self._history(write=True)
            head=rows[-1]['sha256'] if rows else None
            if anterior_sha256!=head: raise ValueError('Revisão desatualizada; consultar histórico.')
            self.contas.exigir(token,Acao.CONFIGURAR)
            self._audit(actor,'configurar_regras',str(len(rows)+1),'iniciado')
            row=a.register(self.root/'configuracoes',config)
            try:
                self._audit(actor,'configurar_regras',row['sha256'],'ok')
            except Exception as exc:
                raise AuditoriaIncerta(f'Revisão {row["sha256"]} registada; auditoria final não confirmada. Consultar histórico, não repetir.') from exc
            return row

    def historico_avaliacoes(self, token, *, pagina=1, limite=50, versao=None, pesquisa=None):
        self.contas.exigir(token,Acao.CONSULTAR); bounds(pagina,limite)
        with LOCK:
            items = p.listing(self.source)['execucoes']
            if versao is not None:
                scope = str(a.m.version_iri(versao))
                items = [item for item in items if item['referencia']['versao'] == scope]
            if pesquisa:
                from .servicos_consulta import PREFIX, local_iri, select, text
                term = text(pesquisa)
                versions = sorted({item['referencia']['versao'] for item in items})
                matches = set()
                for start in range(0, len(versions), 200):
                    iris = ' '.join(map(local_iri, versions[start:start+200]))
                    query = PREFIX + f'''SELECT DISTINCT ?v WHERE {{
                        VALUES ?v {{ {iris} }} ?v rdfs:label ?nome .
                        FILTER(CONTAINS(LCASE(STR(?nome)), LCASE({term}))) }}'''
                    matches.update(str(row.v) for row in select(self.source, query))
                items = [item for item in items if item['referencia']['versao'] in matches]
            return page(items, pagina, limite)

    def resultados_avaliacao(self, token, execucao):
        self.contas.exigir(token,Acao.CONSULTAR)
        with LOCK: return p.results(self.source,execucao)

    def violacoes_avaliacao(self, token, execucao, *, pagina=1, limite=50, aula=None, regra=None):
        self.contas.exigir(token,Acao.CONSULTAR); offset=bounds(pagina,limite)
        run=p.run_iri(execucao); ads=a.ADS
        with LOCK:
            entries,_=p.read_registry(self.source); p.check_graphs(self.source,entries)
            if str(run) not in entries: raise ValueError('Execução não publicada.')
            graph=p.graph_iri(entries[str(run)]['grafo'])
            lesson_filter = ''
            if aula is not None:
                lesson = a.m.version_iri(aula).n3()
                lesson_filter = f'?violacao ({ads.violacaoDaAula.n3()}|^{ads.temViolacao.n3()}) {lesson} .'
            rule_filter = ''
            if regra is not None:
                if regra not in a.m.RULES:
                    raise ValueError('Regra desconhecida.')
                ids = ' '.join(str(node.n3()) for node in self._rule_ids(regra))
                rule_filter = (f'VALUES ?regra {{ {ids} }} ?resultado {ads.resultadoDaConfiguracaoRegra.n3()} ?conf . '
                               f'?conf {ads.configuracaoDaRegra.n3()} ?regra .')
            q=f'''SELECT DISTINCT ?resultado ?violacao ?motivo ?evidencia WHERE {{ GRAPH {graph.n3()} {{
                ?resultado a {ads.ResultadoValidacao.n3()}; {ads.resultadoDaExecucao.n3()} {run.n3()};
                {ads.estadoResultado.n3()} {ads['validacao-violacao'].n3()}; {ads.registaViolacao.n3()} ?violacao;
                {ads.justificacaoResultado.n3()} ?motivo; {ads.referenciaEvidencia.n3()} ?evidencia .
                {lesson_filter} {rule_filter}
            }} }} ORDER BY ?resultado ?violacao ?motivo ?evidencia LIMIT {limite+1} OFFSET {offset}'''
            items=[{'resultado':str(r.resultado),'violacao':str(r.violacao),'motivo':str(r.motivo),
                    'evidencia':json.loads(str(r.evidencia))} for r in self.source.select(q)]
            if len({r['resultado'] for r in items})!=len(items): raise ValueError('Resultados ambíguos.')
            return {'execucao':str(run),'pagina':pagina,'limite':limite,'tem_seguinte':len(items)>limite,
                    'versao': entries[str(run)]['manifesto']['referencia']['versao'], 'itens':items[:limite]}

    def _rule_ids(self, code):
        from rdflib import Literal, URIRef
        term = Literal(code).n3()
        predicate = a.ADS.codigoRegra.n3()
        rows = self.source.select(f'SELECT DISTINCT ?r WHERE {{ ?r {predicate} ?c . FILTER(STR(?c) = {term}) }}')
        return [row.r for row in rows if isinstance(row.r, URIRef)]

    def _immutable(self,version, *, compare_version=compare):
        ads=a.ADS
        q=f'''SELECT DISTINCT ?tipo ?estado WHERE {{ {version.n3()} a {ads.VersaoHorario.n3()};
            {ads.tipoVersao.n3()} ?tipo; {ads.estadoVersao.n3()} ?estado . }}'''
        states={(r.tipo,r.estado) for r in self.source.select(q)}
        if states=={(ads['tipo-original-importada'],ARQUIVADA)}:
            return None  # preserve the historical publication contract
        if len(states)==1 and next(iter(states))[0]==ads['tipo-alteracao-aprovada']:
            if next(iter(states))[1] not in {VIGOR,ARQUIVADA}: raise NaoAutorizado('Alteração aprovada não é imutável.')
            from .servicos_decisao_pedidos import AUD as A8, REG as R8, content_hash, read_request
            from .servicos_variantes import snapshot
            from .servicos_atualizacao import iri, term
            rows=[]
            for row in self.source.select(f'SELECT ?e ?d WHERE {{ GRAPH {term(R8)} {{ ?e a {term(A8.Aplicacao)}; {term(A8.dados)} ?d }} }}'):
                data=json.loads(str(row.d))
                if data.get('versao')==str(version): rows.append((str(row.e),data))
            if len(rows)!=1: raise ValueError('Prova de aplicação ausente ou ambígua.')
            event,data=rows[0]; request=read_request(self.source,iri(data['pedido']))[0]
            if request['estado']!='aplicado' or request['versao_resultante']!=str(version) or request['versao_base_aplicacao']!=data['base'] or request['historico'][-1]['evento']!=event or request['historico'][-1]['autor']!=data['ator'] or data['evento']!=event or content_hash(snapshot(self.source,version))!=data['conteudo_sha256'] or content_hash(snapshot(self.source,iri(data['base'])))!=data['base_sha256']:
                raise ValueError('Conteúdo da alteração não corresponde à aplicação registada.')
            from .servicos_atualizacao import state
            from .bases_variantes import prop
            meta=state(self.source,{'base':f'{term(version)} {prop("derivaDeVersao","originaVersao")} ?v','autor':f'{term(version)} {prop("criadaPor","criouVersao")} ?v'})
            if meta!={'base':{iri(data['base'])},'autor':{iri(data['ator'])}}: raise ValueError('Metadados da aplicação divergentes.')
            origin,h=root(self.source,version)
            diff=compare_version(self.source,str(origin),str(version),limite=1)
            return (str(origin),diff['sha256_direita'],diff['sha256_esquerda'])
        if len(states)!=1 or next(iter(states))[0]!=ads['tipo-variante-proposta'] or next(iter(states))[1] not in {PROPOSTA,VIGOR,ARQUIVADA}:
            raise NaoAutorizado('Só se avaliam originais arquivados ou variantes submetidas e não editáveis.')
        origin,horario=root(self.source,version)
        if origin==version: raise ValueError('Origem de variante inválida.')
        diff=compare_version(self.source,str(origin),str(version),limite=1)
        content=diff['sha256_direita']
        # A submitted variant must match the content frozen by its actual submission.
        q=f"SELECT ?evento ?dados WHERE {{ GRAPH {REG.n3()} {{ ?evento a {AUD.Transicao.n3()}; {AUD.dados.n3()} ?dados }} }}"
        events=[]
        for row in self.source.select(q):
            data=json.loads(str(row.dados))
            if data.get('versao')==str(version) and data.get('acao')==Acao.SUBMETER_VARIANTE.value:
                events.append(data)
        authors={str(row.autor) for row in self.source.select(f"SELECT DISTINCT ?autor WHERE {{ {version.n3()} ({ads.criadaPor.n3()}|^{ads.criouVersao.n3()}) ?autor }}")}
        if (len(events)!=1 or len(authors)!=1 or events[0].get('ator') not in authors
                or events[0].get('horario')!=str(horario) or events[0].get('estado_novo')!='proposta'
                or events[0].get('estado_anterior')!='rascunho' or events[0].get('sha256_conteudo')!=content):
            raise ValueError('Conteúdo da variante não corresponde à submissão registada.')
        return (str(origin),content,diff['sha256_esquerda'])

    def avaliar_publicar(self, token, versao, *, revisao):
        actor=self.contas.exigir(token,Acao.AVALIAR).pessoa
        if not isinstance(versao,str) or type(revisao) is not int or revisao<1: raise ValueError('Versão ou revisão inválida.')
        version=a.m.version_iri(versao)
        with LOCK:
            frozen=self._immutable(version)
            _,rows,_=self._history(write=True)
            if revisao>len(rows): raise ValueError('Revisão inexistente.')
            if not all(callable(getattr(self.source,name,None)) for name in ('upload','fingerprint','update')) or getattr(self.source,'allow_update',True) is False:
                raise ValueError('Publicador não configurado no servidor.')
            run_id='5e-'+uuid4().hex; run=str(a.ADS)+'4f-execucao-'+run_id
            self._audit(actor,'publicar_avaliacao',run,'iniciado')
            try:
                a.export(self.source,version,rows[:revisao],run_id,self.root/'execucoes',
                         catalog_path=self.catalog if 'R05' in rows[revisao-1]['configuracao']['regras'] else None)
                self.contas.exigir(token,Acao.AVALIAR)
                if self._immutable(version)!=frozen:
                    raise ValueError('Conteúdo da versão alterado durante a avaliação.')
                result=p.publish(self.source,self.root/'execucoes'/run_id)
            except Exception as exc:
                try:
                    self._audit(actor,'publicar_avaliacao',run,'nao_confirmado')
                except Exception as audit_exc:
                    raise AuditoriaIncerta(f'Execução {run}: operação e auditoria não confirmadas. Consultar estado, não repetir.') from audit_exc
                raise
            # If audit fails here the publication already exists; do not retry.
            try:
                self._audit(actor,'publicar_avaliacao',run,'ok')
            except Exception as exc:
                raise AuditoriaIncerta(f'Execução {run} publicada; auditoria final não confirmada. Consultar histórico, não repetir.') from exc
            return result

    def avaliacao_reutilizavel(self, token, versao, *, revisao):
        """Confirma a proveniência atual e o conteúdo RDF de uma avaliação existente."""
        self.contas.exigir(token, Acao.AVALIAR)
        if not isinstance(versao, str) or type(revisao) is not int or revisao < 1:
            raise ValueError('Versão ou revisão inválida.')
        version = a.m.version_iri(versao)
        with LOCK:
            entries, rows, _ = self._history()
            if revisao > len(rows):
                raise ValueError('Revisão inexistente.')
            row = rows[revisao - 1]
            candidates = [entry for entry in entries.values()
                          if entry['manifesto']['referencia']['versao'] == str(version)
                          and entry['manifesto']['revisao'] == revisao]
            if not candidates:
                return None
            self._immutable(version)
            config = row['configuracao']

            def file_digest(path):
                return sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()

            reference = {
                'versao': str(version),
                'projecao_sha256': sha256(a.projection_bytes(a.m.project(self.source, version))).hexdigest(),
                'catalogo_sha256': (a.m.load_catalog(self.catalog, config['equivalencias']).sha256
                                    if 'R05' in config['regras'] else None),
            }
            expected = {
                'referencia': reference, 'configuracao_sha256': row['sha256'],
                'mecanismo': a.MECHANISM, 'motor_sha256': file_digest(a.m.__file__),
                'produtor_sha256': file_digest(a.__file__),
                'modelo_sha256': file_digest(a.m.ROOT / 'ontology/modelo.owl'),
            }
            for entry in sorted(candidates, key=lambda item: item['manifesto']['execucao']):
                manifest = entry['manifesto']
                if any(manifest.get(key) != value for key, value in expected.items()):
                    continue
                if self.source.fingerprint(entry['grafo']) != entry['impressao']:
                    raise ValueError('Conteúdo da avaliação publicada divergente.')
                return {'execucao': manifest['execucao']}
            return None
