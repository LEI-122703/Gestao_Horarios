"""Confirma a recusa de escritas sobre os três horários originais no Fuseki real.
Não cria rascunhos no servidor; as escritas são testadas no Dataset dos testes.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets
if __package__:
    from .autenticacao import Contas,NaoAutorizado
    from .cliente_fuseki import FusekiClient
    from .servicos_autorizados import ServicosAutorizados
    from .modelo_ontologia import BASE as ADS
else:
    from autenticacao import Contas,NaoAutorizado
    from cliente_fuseki import FusekiClient
    from servicos_autorizados import ServicosAutorizados
    from modelo_ontologia import BASE as ADS

class ReadOnly(FusekiClient):
    def __init__(self): super().__init__(allow_update=False); self.attempts=0
    def update(self,q):
        self.attempts+=1
        raise AssertionError('Nenhuma escrita deve ser tentada nesta verificação.')

def main():
    with TemporaryDirectory(prefix='ads-5d-demo-') as tmp:
        db=Contas(Path(tmp)/'demo.sqlite3'); password=secrets.token_urlsafe(24)
        db.bootstrap('demo-admin',password); admin=db.login('demo-admin',password)
        db.criar(admin,'demo-owner',password,['utilizador']); owner=db.login('demo-owner',password)
        db.criar(admin,'demo-manager',password,['responsavel_horarios']); manager=db.login('demo-manager',password)
        source=ReadOnly(); service=ServicosAutorizados(db,source)
        checked=[]
        for suffix in ('s1','s2','indeterminado'):
            version=str(ADS['versaohorario-csv-iscte-2022-2023-'+suffix+'-original'])
            page=service.consultar(owner,'aulas',filtros={'versao':version},limite=1)
            if not page['itens']: raise RuntimeError('Amostra original em falta.')
            aula=page['itens'][0]['id']
            for token,changes in ((owner,{'inicio':'14:00','fim':'15:30'}),(manager,{'docentes':[]})):
                try: service.atualizar_aula(token,version,aula,etag='0'*64,alteracoes=changes)
                except NaoAutorizado: pass
                else: raise RuntimeError('A versão original deveria ser protegida.')
            checked.append(suffix)
        print(json.dumps({'ambitos_historicos_protegidos':checked,'operacoes_recusadas':2*len(checked),'tentativas_escrita':source.attempts,'contas':'temporarias e sinteticas'},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
