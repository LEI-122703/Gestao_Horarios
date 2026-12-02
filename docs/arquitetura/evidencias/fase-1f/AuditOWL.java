import java.io.File;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import org.semanticweb.HermiT.ReasonerFactory;
import org.semanticweb.owlapi.apibinding.OWLManager;
import org.semanticweb.owlapi.model.AxiomType;
import org.semanticweb.owlapi.model.IRI;
import org.semanticweb.owlapi.model.OWLAnnotationAssertionAxiom;
import org.semanticweb.owlapi.model.OWLAxiom;
import org.semanticweb.owlapi.model.OWLOntology;
import org.semanticweb.owlapi.profiles.OWL2DLProfile;
import org.semanticweb.owlapi.reasoner.InferenceType;

class AuditOWL {
    static OWLOntology load(String path) throws Exception {
        return OWLManager.createOWLOntologyManager().loadOntologyFromOntologyDocument(new File(path));
    }

    static void profile(String label, OWLOntology ontology) {
        var result = new OWL2DLProfile().checkOntology(ontology);
        System.out.println("PROFILE " + label + " " + result.isInProfile() + " violations=" + result.getViolations().size());
        for (var violation : result.getViolations())
            System.out.println("VIOLATION " + violation.getClass().getSimpleName() + " " + violation.getAxiom());
    }

    static HashSet<OWLAxiom> normalized(OWLOntology ontology) {
        var factory = ontology.getOWLOntologyManager().getOWLDataFactory();
        var result = new HashSet<OWLAxiom>();
        int normalized = 0;
        for (var axiom : ontology.getAxioms()) {
            if (axiom instanceof OWLAnnotationAssertionAxiom assertion
                && assertion.getSubject().isAnonymous()
                && assertion.getProperty().getIRI().equals(IRI.create("http://www.w3.org/2000/01/rdf-schema#seeAlso"))
                && assertion.getValue().equals(IRI.create("https://example.org/ads/iscte#regra-capacidade-normal"))) {
                normalized++;
                result.add(factory.getOWLAnnotationAssertionAxiom(assertion.getProperty(),
                    factory.getOWLAnonymousIndividual("referencia-isolada-capacidade"),
                    assertion.getValue(), assertion.getAnnotations()));
            } else {
                result.add(axiom);
            }
        }
        if (normalized != 1)
            throw new IllegalStateException("A anotação anónima de proveniência não é única.");
        return result;
    }

    public static void main(String[] args) throws Exception {
        String report = System.getenv("ADS_OWL_AUDIT_OUTPUT");
        if (report != null) System.setOut(new PrintStream(report, StandardCharsets.UTF_8));
        var original = load(args[0]);
        profile("original", original);
        if (args.length == 1) return;
        var logical = load(args[1]);
        var originalAxioms = normalized(original);
        var copyAxioms = normalized(logical);
        var removed = new HashSet<>(originalAxioms);
        var added = new HashSet<>(copyAxioms);
        removed.removeAll(copyAxioms);
        added.removeAll(originalAxioms);
        System.out.println("COMPARISON standalone rdfs:seeAlso anonymous subject normalized; full annotation preserved.");
        System.out.println("DIFF removed=" + removed.size() + " added=" + added.size());
        for (var axiom : removed) System.out.println("REMOVED " + axiom);
        for (var axiom : added) System.out.println("ADDED " + axiom);
        var rules = original.getAxioms(AxiomType.SWRL_RULE);
        if (rules.size() != 2 || !removed.equals(rules) || !added.isEmpty())
            throw new IllegalStateException("A diferença excede os dois axiomas SWRL/SQWRL.");
        for (int i = 1; i < args.length; i++) {
            String label = new File(args[i]).getName();
            var view = load(args[i]);
            profile(label, view);
            var reasoner = new ReasonerFactory().createReasoner(view);
            try {
                reasoner.precomputeInferences(InferenceType.CLASS_HIERARCHY);
                boolean consistent = reasoner.isConsistent();
                var unsatisfiable = reasoner.getUnsatisfiableClasses().getEntitiesMinusBottom();
                System.out.println("HERMIT " + label + " axioms=" + view.getAxiomCount()
                    + " consistent=" + consistent + " unsatisfiable=" + unsatisfiable);
                if (!consistent || !unsatisfiable.isEmpty())
                    throw new IllegalStateException("Classificação inválida em " + label);
            } finally {
                reasoner.dispose();
            }
        }
    }
}
