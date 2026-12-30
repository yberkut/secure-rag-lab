# 0020. Where to run it: everything stays on this machine

- **Stage:** step 7. **Date:** 2026-12-30. Prices and pages were read on 2026-12-29.
- **Status:** chosen by the Operator: the lab stays local. The table is kept for the day when somebody asks "and for a real fund?". Nothing
  is rented, and no text of the corpus left this machine.

## Context

Decision 0019 says the agent path is good enough on one laptop, with one user at a time. The fund (made up) has 12 people. Its papers
are investment memos, pay tables and side letters. So the first question is where the text goes, and the second is the price.

**The load, a guess:** 12 people, 20 questions a day each, 21 days: 5,040 questions a month. **Measured:** one question of the agent
path is 6,067 tokens in and 127 out (mean of the 800 replies of decision 0019).

## The table

Prices are without VAT, for the hardware or the tokens only. "First year" has the setup fee.

| | This laptop | Server, no GPU | Server with a GPU | The same model through an API |
|---|---|---|---|---|
| Example | i7-12700H, GPU 6 GB | Hetzner AX42, 64 GB RAM [1] | Hetzner GEX45, RTX PRO 4000 SFF, 24 GB [2] | TensorX, `qwen4-35b-a3b` [3] |
| Price | owned already | EUR 99 a month + 49 once | EUR 214 a month + 209 once | USD 0.06 per million tokens in, 0.36 out |
| First year | not counted | EUR 1,237 | EUR 2,777 | about USD 25, plus a server for the app |
| Time per question | median 12-14 s, **measured** | median 44 s, **measured on this laptop's CPU**, 10 questions | about 4 s, **a guess** (below) | not measured |
| Where the text goes | nowhere | a rented machine in Germany or Finland | a rented machine in Finland | question and found chunks go to the provider |
| Who else handles it | nobody | the host | the host | the API provider and the host of the app |
| Are the numbers of decision 0019 valid? | yes | for quality yes, for time no | after the four runs again | no: another build of the model (FP8) |
| Main problem | one laptop, one user, no backup | too slow | one server, the fund looks after it | one more company sees the text |

**Other models through an API,** for the same 5,040 questions a month: Claude Haiku 5.5 about USD 3, Claude Sonnet 5.6 about USD 68,
Claude Opus 5.6 about USD 135 [4]. Their answers are not measured here, and their tokens are counted differently, so these are rough.

## How the times were found

- **No GPU, measured.** The same model file in a container without the GPU: it reads about 38 tokens a second and writes about 9. The same
  10 questions took a median of 44 s, against 10.5 s with the small GPU. All 10 answers were right. That fails row 6 of decision
  0019 (15 s). The AX42 has another CPU; it may be faster, but it has to be about 3 times faster.
- **With a GPU, a guess.** One author measured an RTX PRO 4000 Blackwell SFF: 2,133 tokens a second in at 24,576 tokens, and 161 out for
  one user, 85 each for four [5]. By that, 6,067 in and 127 out take about 4 s. It was the author's own smaller build of the model, a
  changed llama.cpp, and the card ran at 120 W, above its rated 70 W. Our file is bigger: on another 24 GB card (L4) it took 22,316 MiB of 23,034 and wrote 58 tokens a second [6]. So it
  fits, but barely, and may be slower.

## What the providers say about the text

- **Hetzner** offers a contract for data processing under Article 28 of the GDPR, and makes no changes to it for one customer [7].
- **TensorX** says prompts and answers are "held in volatile memory only for the lifetime of the request" and are not used for
  training; it keeps token counts and API logs up to 12 months [8]. These are its own words. Its contract was not read.
- **Anthropic** says API inputs and outputs are deleted within 30 days, with some exceptions [9], and kept data is not used for training without permission [10].
  Data at rest is in the US only; the model runs in the US or anywhere [11]. Amazon Bedrock and Google Cloud sell the same models with
  regional endpoints for 10 % more [4]; their EU terms were not read.
- **The law, not legal advice.** A processor needs a contract (GDPR, Article 28 [12]). Text sent outside the EU needs the extra rules of
  Article 44 [13]. DORA covers managers of alternative investment funds, with an exception for some of them [14]. It asks for a
  register of all ICT contracts, and for the places where data is processed to be in the contract [15][16]. A rented server is such a contract too.

## Two options

- **A. Everything stays on this machine:** the model, the index, the app and the measures.
- **B. Rent a place for it now:** a server with a GPU, or an API.

## The choice is A, because

- **The lab does not need B.** It has one user and made-up papers. The agent path passes all six rows of decision 0019 here.
- **No text leaves the machine.** `LlamaServer` refuses every address that is not this machine, and that rule stays.
- **The numbers stay valid.** Another machine or another build of the model needs the four runs again.
- **It costs nothing more.**

## What we lose

- **Speed.** 12-14 s for a question, where a server with a GPU may need about 4 s.
- **We do not know how it works for several people at once,** or on another machine. Those stay guesses.
- **One laptop.** If it is off, the lab is off.

## If a real fund asks one day

The laptop is not a service, and the server without a GPU is too slow. That leaves two:

- **A rented server with a GPU in the EU** (about EUR 214 a month, EUR 18 a person). The text goes to one place, and the code and the
  model file stay the same. This is the first one to try for papers like these.
- **An API in the EU for the same open model.** About 100 times cheaper for the tokens. But one more company gets, for each question, the
  very chunks that the access rights protect.

Before real papers go anywhere: the four runs of decision 0019 on that place, a test with several users at once, real sign-in, a contract with the
host, encrypted disks, and a lawyer's answer on DORA. Hetzner and TensorX are examples with public prices, not a choice of provider.

## Sources

Read on 2026-12-29. [5] and [6] are blogs with one author's own tests. [12]-[16] are copies of the EU texts on other sites.

1. <https://www.hetzner.com/dedicated-rootserver/ax42/>
2. <https://www.hetzner.com/dedicated-rootserver/gex44/> (the page shows the GEX45)
3. <https://tensorx.ai/pricing/>
4. <https://platform.claude.com/docs/en/about-claude/pricing>
5. <https://piszczek.pl/blog/qwen4-35b-a3b-1m-context-24gb-gpu>
6. <https://dev.to/_bd591a1907f9af94491a9/qwen4-35b-a3b-benchmark-a4000-16gb-vs-l4-24gb-gem>
7. <https://docs.hetzner.com/general/general-terms-and-conditions/data-privacy-faq/>
8. <https://tensorx.ai/privacy-policy/>
9. <https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data>
10. <https://platform.claude.com/docs/en/manage-claude/api-and-data-retention>
11. <https://platform.claude.com/docs/en/manage-claude/data-residency>
12. <https://gdpr-info.eu/art-28-gdpr/>
13. <https://gdpr-info.eu/art-44-gdpr/>
14. <https://www.digital-operational-resilience-act.com/Article_2.html>
15. <https://www.digital-operational-resilience-act.com/Article_28.html>
16. <https://www.digital-operational-resilience-act.com/Article_30.html>
