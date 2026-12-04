"""Cópia lógica com uma atividade de cada estado; não escreve o modelo."""
from tempfile import mkdtemp
from rdflib import Graph, RDF
if __package__:
    from .modelo_ontologia import BASE as ADS, ROOT, load_model
    from .preparar_validacao_ontologia import remove_rules, OUTPUT_ROOT
else:
    from modelo_ontologia import BASE as ADS, ROOT, load_model
    from preparar_validacao_ontologia import remove_rules, OUTPUT_ROOT


def main():
    source=Graph().parse(ROOT/'ontology/horarios.owl',format='xml')
    graph=load_model()
    remove_rules(graph)
    for status in ('Confirmada','Ambígua','Não encontrada'):
        activities=sorted(a for a in source.subjects(RDF.type,ADS.AtividadeDocente) if str(source.value(a,ADS.estadoCorrespondenciaAtividade))==status)
        if not activities:
            raise ValueError('Gera primeiro a exportação com --docentes.')
        node=activities[0]
        for triple in source.triples((node,None,None)): graph.add(triple)
        for prop in (ADS.docenteDaAtividade,ADS.ucReconciliadaAtividade):
            for target in source.objects(node,prop):
                for triple in source.triples((target,None,None)): graph.add(triple)
    OUTPUT_ROOT.mkdir(parents=True,exist_ok=True)
    path=__import__('pathlib').Path(mkdtemp(prefix='ads-docentes-',dir=OUTPUT_ROOT))/'validacao-hermit-docentes.owl'
    graph.serialize(destination=path,format='xml')
    print(path)

if __name__=='__main__': main()
