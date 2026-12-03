"""Demonstração de autenticação: contas efémeras, consultas Fuseki só de leitura."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets
if __package__:
    from .autenticacao import Contas,NaoAutenticado,NaoAutorizado
    from .servicos_autorizados import ServicosAutorizados
    from .cliente_fuseki import FusekiClient
else:
    from autenticacao import Contas,NaoAutenticado,NaoAutorizado
    from servicos_autorizados import ServicosAutorizados
    from cliente_fuseki import FusekiClient


def require_denial(fn,cls):
    try: fn()
    except cls: return
    raise RuntimeError('A operação deveria ter sido recusada.')


def main():
    with TemporaryDirectory(prefix='ads-auth-demo-') as tmp:
        db=Contas(Path(tmp)/'demo.sqlite3'); password=secrets.token_urlsafe(24)
        db.bootstrap('demo-admin',password); admin=db.login('demo-admin',password)
        db.criar(admin,'demo-user',password,['utilizador']); user=db.login('demo-user',password)
        service=ServicosAutorizados(db,FusekiClient())
        require_denial(lambda:service.consultar(None,'horarios'),NaoAutenticado)
        require_denial(lambda:service.consultar(admin,'horarios'),NaoAutorizado)
        result=service.consultar(user,'horarios',limite=2,total=True)
        if result['total']!=3 or len(result['itens'])!=2 or not result['tem_seguinte']: raise RuntimeError('Snapshot inesperado.')
        db.atualizar(admin,'demo-user',ativo=False)
        require_denial(lambda:service.consultar(user,'horarios'),NaoAutenticado)
        db.logout(admin)
        print(json.dumps({'dados_contas':'exclusivamente sintéticos e temporários','sem_sessao':'recusado','administrador_isolado':'recusado','utilizador':'autorizado','horarios':result['total'],'sessao_revogada':'recusado','escritas_fuseki':0},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
