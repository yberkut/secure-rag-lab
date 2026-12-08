# Made-up data

Everything here is invented. Any match with a real company or person is chance.

```powershell
uv run python -m lab.datagen
```

This writes `data/generated/` (not in git) and `eval/golden.yaml` (in git). Same seed, same data.
`uv run pytest` checks the golden set against the data.

## The world

- **Fund:** Varnholt Capital. World date: 1 December 2026. 38 companies, 44 deals from 2016 to 2026.
- **People:** 12 named people in five groups: partners (Mara the CEO, Tomas, Ingrid), analysts (Leo, Priya,
  Sam, Dana, Kim the new hire), finance (Ruth, Owen), hr (Nadia), compliance (Victor). Everyone is in
  `all-staff`.
- **Code:** `src/lab/datagen/world.py` (people, deals), `docs.py` (documents and rights), `golden.py`.

## Sources and rights

| Source | Files | Right |
|---|---|---|
| `sharepoint/deals/<company>/` | memo `.docx`, board deck `.pptx` | partners, analysts; code-named deals: partners |
| `sharepoint/finance/` | deal ledger `.xlsx`, LP reports `.pdf` | partners, finance |
| `sharepoint/hr/` | salaries `.xlsx`, hiring plan `.docx` | hr + Mara; hr + partners |
| `sharepoint/policies/` | handbook, compliance manual `.pdf` | all-staff |
| `sharepoint/compliance/` | compliance review `.docx` | compliance, partners |
| `sharepoint/research/` | sector outlooks `.docx` | partners, analysts |
| `mail/<mailbox>/` | `.eml` | the mailbox owner |
| `calls/` | `.vtt` transcripts | the call participants |
| `sharepoint/committee/`, `sharepoint/policies/travel-policy-*.pdf`, `calls/*-investment-committee.vtt` | five LONG documents (about 3,100 to 3,400 tokens each, `long_docs.py`): two look-alike memos, two look-alike policies, one meeting | partners, analysts; all-staff; the five people in the meeting |

## Files next to the data

- `manifest.jsonl`: one line per document: id, path, rights, flags, and the true plain text.
- `people.json`, `deals.json`: the truth for the rights and the counting questions.

## The large corpus next to the main one (decision 0011)

```powershell
uv run python -m lab.datagen.large
```

This writes `data/generated-large/` (not in git, about a minute) and `eval/golden-large.yaml` (in git). Same
fund, same twelve people, same kinds of rights; its own seed and 360 other made-up companies. The main
corpus above and `eval/golden.yaml` do not change, so every lesson output and test that quotes them stays true.

- **Size:** 2,082 documents, 786,180 tokens (the model's tokenizer), median 100 tokens. 1,932 short documents in
  the formats of the main corpus. 150 long documents, 1,818 to 5,949 tokens (`src/lab/datagen/large_long.py`),
  in six families: 40 investment committee memos, 30 quarterly portfolio reviews (10 companies x 3 look-alike
  quarters), 24 policies (6 kinds x 4 look-alike years, `.pdf`), 20 committee meeting transcripts (`.vtt`),
  20 technical due diligence reports, 16 LP side letters. Only the first section names the company or year.
- **Golden set:** 150 questions: 50 `normal` (right document in the top k) and 100 `long` (the chunk that holds
  the answer in the top k; the answer is in its document exactly once). Each long question has `family`,
  `section` and `where` (start, middle or end of the document).
- **Rights:** deal papers partners + analysts (about 5 % of the companies partners only), finance papers
  partners + finance, policies all-staff, mail its owner, calls and meetings their participants.
- **Commands with `--large`:** `lab.rag.evaluate` (also `--compare`), `lab.rag.hnsw_demo`, `lab.rag.cost`.
  Vectors are cached in `.cache/vectors-large/`, apart from the main cache. The first run of a new chunk
  setting embeds about a million tokens: about 6 to 12 minutes on this machine.

## Demo files outside the corpus

`uv run python -m lab.datagen.tables_demo` writes `data/tables-demo/` (not in git): a Word memo and a PDF
with the same 30-row table of deals (the PDF table has drawn borders and crosses a page break). Lesson 07,
decision 0010. They are not in `manifest.jsonl`, so they do not change the corpus or the golden set.
