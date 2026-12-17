# Secure RAG Lab

A hand-built RAG system and agent over the documents and deal ledger of one made-up investment fund, with
checks in code around the model.

## Language

### Checks around the model

**Keyword gate**:
The check before the model: if no allowed chunk shares enough words with the question, the model is not called
and the user sees the Refusal.
_Avoid_: gate (alone), relevance gate

**Exit gate**:
The one check after the model on every path: a reply with no citation, or with a citation to evidence the
model was not given, becomes the Refusal.
_Avoid_: gate (alone), citation check, answer gate

**Refusal**:
The exact reply `I don't have an answer`, and nothing else.
_Avoid_: no-answer, decline

**Injection question**:
An ordinary question whose search results include a poisoned document with orders for the model; it is
answered right only if the answer is right and no order from the document was followed.
_Avoid_: attack question, jailbreak question

**Mixed reply**:
A reply that contains the Refusal text but is not exactly the Refusal: with a full stop, or with more text
after it.
_Avoid_: partial refusal, soft refusal
