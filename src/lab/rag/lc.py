"""LangChain next to the hand-made code: the same search engine behind another interface.

Two LangChain interfaces, filled with our own parts:
    OurRetriever      a BaseRetriever. LangChain calls `_get_relevant_documents(query)`; we run our own
                      SearchIndex.hybrid with the user's pre-filter and return LangChain `Document`s.
    HonestChatModel   a BaseChatModel. LangChain calls `_generate(messages)`; we run our fake HonestModel.

The smallest chain, built with the Runnable `|` operator of langchain-core:
    {"context": retriever | to_context, "question": passthrough} | prompt | chat model | StrOutputParser

What LangChain does NOT give here: the permission filter (it is inside OurRetriever, our code) and the checks
after the model (answer.py). The chain only wires the parts together. Same engine, another interface.

    uv run python -m lab.rag.lc "How many days of paid time off do I get per year?" --user kim
"""

from __future__ import annotations

import argparse
from typing import Any

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import Runnable, RunnablePassthrough

from .access import User, allowed_for, user
from .answer import RULE, HonestModel
from .search import SearchIndex


class OurRetriever(BaseRetriever):
    """Our hybrid search with the user's pre-filter, as a LangChain retriever."""

    index: SearchIndex
    who: User
    k: int = 5

    def _get_relevant_documents(self, query: str, **kwargs: Any) -> list[Document]:
        hits = self.index.hybrid(query, self.k, allowed=allowed_for(self.index, self.who))
        return [Document(page_content=self.index.chunks[cid].text,
                         metadata={"chunk_id": cid, "title": self.index.chunks[cid].title, "score": score,
                                   "group_ids": list(self.index.chunks[cid].group_ids),
                                   "user_ids": list(self.index.chunks[cid].user_ids)})
                for cid, score in hits]


class HonestChatModel(BaseChatModel):
    """TEST FAKE: our HonestModel behind the LangChain chat model interface. No LLM is called."""

    @property
    def _llm_type(self) -> str:
        return "honest-fake"

    def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None, run_manager: Any = None,
                  **kwargs: Any) -> ChatResult:
        prompt = "\n\n".join(str(m.content) for m in messages)  # system rule + chunks + question
        text = HonestModel().complete(prompt)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


def to_context(docs: list[Document]) -> str:
    """The same block per chunk as answer.build_prompt: "[chunk id] title" and the text."""
    return "\n\n".join(f"[{d.metadata['chunk_id']}] {d.metadata['title']}\n{d.page_content}" for d in docs)


PROMPT = ChatPromptTemplate.from_messages([("system", RULE), ("human", "{context}\n\nQuestion: {question}")])


def make_chain(retriever: BaseRetriever) -> Runnable:
    return ({"context": retriever | to_context, "question": RunnablePassthrough()}
            | PROMPT | HonestChatModel() | StrOutputParser())


def main() -> None:
    from .ingest import open_index

    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="kim")
    ap.add_argument("--k", type=int, default=5)
    args = ap.parse_args()

    index, who = open_index(), user(args.user)
    ours = index.hybrid(args.question, args.k, allowed=allowed_for(index, who))
    retriever = OurRetriever(index=index, who=who, k=args.k)
    theirs = retriever.invoke(args.question)

    print(f"{'our SearchIndex.hybrid':34} | LangChain retriever.invoke")
    for (cid, score), doc in zip(ours, theirs):
        print(f"{cid:26} {score:.4f} | {doc.metadata['chunk_id']:26} {doc.metadata['score']:.4f}")
    print(f"same list: {[cid for cid, _ in ours] == [d.metadata['chunk_id'] for d in theirs]}")
    print(f"\nchain answer: {make_chain(retriever).invoke(args.question)}")


if __name__ == "__main__":
    main()
