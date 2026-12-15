# SPECTRA ontology

SPECTRA connects 3GPP RAN contributions, recorded decisions, change requests and specification clauses. The OWL vocabulary defines the terms and relations. The SHACL shapes describe how to validate records that use them.

- [Browse the vocabulary](https://w3id.org/spectra)
- [Download the OWL vocabulary](docs/spectra.ttl) or [the SHACL shapes](docs/spectra-shapes.ttl)
- [Linked Open Vocabularies entry](https://lov.linkeddata.es/dataset/vocabs/spectra)
- [VLDB benchmark, data and reproduction guide](https://github.com/spectra-ontology/vldb-2027)

The [versioned SHACL file](https://spectra-ontology.github.io/spec-trace/1.2.0/spectra-shapes.ttl) imports the [1.2.0 vocabulary](https://w3id.org/spectra/1.2.0). For offline validation, use the two Turtle files in [docs](docs/). The [build record](docs/ontology_build.json) maps the public release to the construction snapshot.

Use the namespace `https://w3id.org/spectra#` with the prefix `spectra:`. The ontology credits [Sihyeon Choi](https://orcid.org/0000-0002-3471-1498) as creator and the SPECTRA Ontology Project as publisher. The vocabulary, shapes and documentation are licensed under [CC BY 4.0](LICENSE).
