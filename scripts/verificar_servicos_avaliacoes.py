"""Validate authenticated access to the existing 4F publications; no writes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets
if __package__:
    from .autenticacao import Contas,NaoAutorizado,NaoAutenticado
    from .servicos_autorizados import ServicosAutorizados
    from .cliente_fuseki import FusekiClient
    from .publicar_avaliacoes_fuseki import RUN_PREFIX
else:
    from autenticacao import Contas,NaoAutorizado,NaoAutenticado
    from servicos_autorizados import ServicosAutorizados
    from cliente_fuseki import FusekiClient
    from publicar_avaliacoes_fuseki import RUN_PREFIX

class ReadOnly(FusekiClient):
    def __init__(self): super().__init__(allow_update=False);self.attempts=0
    def update(self,q): self.attempts+=1;raise AssertionError('Nenhuma escrita permitida.')
    def upload(self,*args): self.attempts+=1;raise AssertionError('Nenhuma escrita permitida.')

def deny(call,error):
    try: call()
    except error: return
    raise RuntimeError('A operação deveria ter sido recusada.')

def main():
    with TemporaryDirectory(prefix='ads-5e-demo-') as tmp:
        db=Contas(Path(tmp)/'demo.sqlite3');pw=secrets.token_urlsafe(24)
        db.bootstrap('demo-admin',pw);admin=db.login('demo-admin',pw)
        db.criar(admin,'demo-reader',pw,['utilizador']);reader=db.login('demo-reader',pw)
        db.criar(admin,'demo-manager',pw,['responsavel_horarios']);manager=db.login('demo-manager',pw)
        source=ReadOnly();service=ServicosAutorizados(db,source,avaliacoes_root=Path(tmp)/'read-only')
        deny(lambda:service.configuracoes(None),NaoAutenticado)
        deny(lambda:service.configuracoes(admin),NaoAutorizado)
        deny(lambda:service.registar_configuracao(reader,{},anterior_sha256=None),NaoAutorizado)
        deny(lambda:service.avaliar_publicar(reader,'invalid',revisao=1),NaoAutorizado)
        revisions=service.configuracoes(manager,limite=2)['itens']
        if [r['configuracao']['limite_duracao'] for r in revisions]!=[180,240] or not all(r['publicada'] for r in revisions):
            raise RuntimeError('Revisões de referência divergentes.')
        history=service.historico_avaliacoes(reader,limite=2)
        ids={r['execucao'] for r in history['itens']}
        expected={RUN_PREFIX+'r02-180',RUN_PREFIX+'r02-240'}
        if ids!=expected or history['tem_seguinte']: raise RuntimeError('Histórico de referência divergente.')
        counts={}
        for suffix,expected_count in [('r02-180',1228),('r02-240',875)]:
            run=RUN_PREFIX+suffix
            result=service.resultados_avaliacao(reader,run)['regras']['R02']['Violação']
            if result!=expected_count: raise RuntimeError('Contagem divergente.')
            counts[suffix]=result
        run=RUN_PREFIX+'r02-180'
        pages=[service.violacoes_avaliacao(reader,run,pagina=i,limite=3) for i in (1,2)]
        rows=[r for page in pages for r in page['itens']]
        if len(rows)!=6 or len({r['resultado'] for r in rows})!=6 or not all(page['tem_seguinte'] for page in pages):
            raise RuntimeError('Paginação das violações divergente.')
        if (Path(tmp)/'read-only').exists() or source.attempts: raise RuntimeError('Escrita inesperada.')
        print(json.dumps({'revisoes_publicadas':2,'avaliacoes_publicadas':2,'violacoes':counts,'violacoes_paginadas_distintas':6,'operacoes_nao_autorizadas_recusadas':4,'escritas_fuseki':source.attempts,'contas':'temporarias e sinteticas'},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
