# Road and shelter state from crisis messages: a knowledge graph with explicit scope and time

Code, rules, reference data and results for hourly road states during three Californian wildfires:
Lilac (2017), Cranston (2018) and Saddleridge (2019). Short messages are turned into reports by
rules, placed on OpenStreetMap road segments, stored as RDF, and ordered in time by SHACL-AF rules.
No generative model is used in the extraction, the rules or the routing.

This is research code. **It must not be used in a real evacuation.**

## Layout

| Path | What |
| --- | --- |
| `code/` | first version: extraction, ontology (`em-ontology.ttl`), rules (`em-rules.ttl`), constraints (`em-shapes.ttl`), graph, scoring |
| `experiments/` | the three-fire experiments and the revised method (`em-rules-3.ttl`, `revised.py`) |
| `experiments/reference-*.csv` | closing and opening times of the road stretches, with their sources |
| `experiments/reading-*.csv` | statements coded one by one: time, road, stretch, status (no text) |
| `results/lilac/gold-annotation.csv` | reference labels of the Lilac Fire (no text; `source` is a post number or a link) |
| `published/` | our results: extracted reports without texts, and all scores |
| `compare.py` | compares a new run with `published/` |

## Data: the message texts are not here

The messages belong to their authors, and the terms of the platforms do not let us pass the texts on.
The repository therefore holds only time, source type, CrisisFACTS identifier and the extracted fields.
`code/get_data.py` downloads the texts (one file, 7 MB) from the public repository of the
[CrisisFACTS track](https://github.com/crisisfacts/utilities). Check the terms of the track, X and Reddit
before you use or share them. The scripts then write reports with texts into `experiments/` and
`results/`; `.gitignore` keeps these files out of the repository.

Road networks: © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/).
They are included because the live map has changed since. Place coordinates: Nominatim, same licence.

## Reproduce

Python 3.14 with the versions in `requirements.txt`. Run from the folders shown.

```
pip install -r requirements.txt
cd code
python get_data.py
python lilac_extract.py

cd ../experiments
python pipeline.py                 # reports of Lilac and Saddleridge, about 6 minutes
python pipeline3.py                # reports of Cranston
python score.py                    # first version, about 2 minutes
python score3.py
python extra.py
python route_detail.py
python improve.py lilac            # the changes one by one; also saddleridge, cranston
python revised.py score lilac      # revised method; also saddleridge, cranston
python revised.py route            # route and shelter choice
python revised.py engine           # general SHACL engine against set queries
python revised.py kg cranston      # RDF graph, rules, validation: 3 minutes; the other two 10 to 25

cd ..
python compare.py
python scripts/figures.py 3 4      # map and certainty test
```

`revised.py` needs the reports that `improve.py` writes for the same fire. `kg_check.py` checks the graphs
of the first version and takes about an hour. `get_network2.py`, `get_network3.py` and `places3.py` show how
the networks were made; running them replaces the included files with today's map.

## Limits

- The revised rules were designed after the errors of all three fires had been seen, so no fire tests them independently.
- The reference tables and the coded statements were prepared with an AI assistant; one second annotator labelled the messages independently, but checked the opening and closing times of the second and third fires at five moments only.
- The Lilac reference is computed from labels with nearly the same rules as the graph, which favours the graph.

## Use of AI

Parts of the code, the reference tables and this documentation were written with an AI assistant under the
author's direction.

## Licence

The code, rules, reference tables and results are under the MIT licence (`LICENSE`). The road networks
(`*.graphml`) and place coordinates are OpenStreetMap data under the ODbL. The message texts that
`code/get_data.py` downloads are not covered by either licence.

## Author

Ali Mansour
