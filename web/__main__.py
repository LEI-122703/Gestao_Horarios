"""Arranque local sem depuração."""
import argparse
import re
import time
from . import create_app
from .environment import Environment, PARTITIONS, SCOPES, initialize
from .jobs import worker_lock
from scripts.autenticacao import prompt_password


def run_worker(app, environment, *, stop_requested=lambda: False):
    with worker_lock(environment.directory / 'operacao.lock'):
        jobs = app.extensions['ads_jobs']
        jobs.recover()
        print('Trabalhador operacional ativo.', flush=True)
        while not stop_requested():
            if not jobs.run_one(app.extensions['ads_sessions'], app.extensions['ads_auth'],
                                app.extensions['ads_operational']):
                time.sleep(.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--operacional', metavar='DATASET')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--inicializar-s2', action='store_true')
    action.add_argument('--inicializar', choices=tuple(SCOPES), metavar='{s1,s2,completo}')
    action.add_argument('--bootstrap', metavar='UTILIZADOR')
    action.add_argument('--worker', action='store_true')
    action.add_argument('--confirmar-reconciliacao', metavar='TAREFA')
    args = parser.parse_args()
    if (args.inicializar_s2 or args.inicializar or args.bootstrap or args.worker or args.confirmar_reconciliacao) and not args.operacional:
        parser.error('A operação exige --operacional DATASET.')
    environment = Environment.local(args.operacional) if args.operacional else None
    try:
        scope = 's2' if args.inicializar_s2 else args.inicializar
        if scope:
            triples = initialize(environment, scope)
            count = sum(PARTITIONS[key][1] for key in SCOPES[scope])
            print(f'Inicializado em 3031 com {triples} triplos e {count} aulas ({scope}).')
            return
        if args.bootstrap:
            environment.contas().bootstrap(args.bootstrap, prompt_password(True))
            print('Conta administrativa criada no ambiente operacional.')
            return
        app = create_app(operational=environment)
        if args.confirmar_reconciliacao:
            if not re.fullmatch(r'[0-9a-f]{32}', args.confirmar_reconciliacao):
                raise ValueError('Identificador de tarefa inválido.')
            app.extensions['ads_jobs'].reconcile(args.confirmar_reconciliacao)
            print('Reconciliação registada. A tarefa não foi repetida.')
            return
        if args.worker:
            run_worker(app, environment)
        else:
            app.run(host='127.0.0.1', port=args.port, debug=False, use_reloader=False)
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f'Não foi possível iniciar a operação: {exc}\n')


if __name__ == '__main__':
    main()
