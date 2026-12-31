// C4 model of the secure RAG lab: a permission-aware assistant over the documents of a made-up investment fund.
// The colour of a box shows its level: system blue, container sand, component green, outside system grey.
// The line and the strength of the colour show the state (the c4 plugin, rules.md, "The look"):
//   solid line   built and tested, full colour
//   dashed line  tag Partial, pale colour: built, but a part of it is a simplification or is still planned
//   dotted line  tag Missing, white: only in the plan
// Sources: the code (src/lab/rag/*.py), README.md, docs/adr/ up to 0023, and the plan of the next steps ("planned").
// State on 2026-12-30. A guess is marked "guess".
// Identifiers are hierarchical. layout.py keys on them. No autoLayout anywhere.
workspace "Secure RAG Lab" "A permission-aware assistant over the documents of a made-up investment fund." {

    !identifiers hierarchical

    model {
        // source: README.md "What the data is", world.py (partners, analysts, HR and compliance)
        employee = person "Fund employee" "A partner, an analyst, HR or compliance. Asks in plain words, sees only what their rights allow."
        // source: README.md, "How to run": one person runs every command
        maintainer = person "Maintainer" "Builds the system, runs the ingestion and measures the answers."

        rag = softwareSystem "Secure RAG Lab" "Answers from the fund's documents with sources, or says: I don't have an answer." {
            tags "Partial"

            // planned: a web chat as a thin client
            webchat = container "Web chat" "A thin client. Signs the employee in and shows the answer with its sources." "Not chosen yet" {
                tags "Missing"
            }
            // planned: people and groups from an identity provider. Keycloak is a proposal.
            idp = container "Identity provider" "Knows the people and their groups. Gives a token." "Keycloak (proposal)" {
                tags "Missing"
            }
            // source: mcp_server.py, README.md "Limits". Authorization is planned.
            mcp = container "MCP server" "One tool, search_documents. The user is a name from LAB_USER, not a credential." "Python, MCP" {
                tags "Partial"
            }
            // source: answer.py, agent.py, gate.py, search.py, rights.py, llama.py. HTTP API: planned.
            core = container "Answer Engine" "Search with rights, an agent with tools, one exit gate. Runs from commands, no HTTP API yet." "Python" {
                tags "Partial"

                // planned: takes a question and the user's token, gives an answer with citations
                api = component "HTTP API" "One door for every channel. Takes the question and the user's token." "Not chosen yet" {
                    tags "Missing"
                }
                // source: agent.py (run_agent, MAX_STEPS)
                agent = component "Agent loop" "The model picks a tool, our code runs it. At most 5 steps, tools made for one user." "agent.py"
                // source: answer.py, search.py (SearchIndex.relevant)
                answer = component "Answer pipeline" "One search, then one prompt with chunk ids. A weak search: the model is not called." "answer.py"
                // source: search.py, bm25.py, vector.py, rrf.py (decisions 0002, 0006, 0018)
                search = component "Hybrid search" "BM25 and vectors, joined with RRF. No search without a user. Filter before ranking." "search.py"
                // source: rights.py (user() takes the groups from the made-up world). Token: planned.
                rights = component "Rights" "Which chunks this user may see. Today the groups come from the test data, not a token." "rights.py" {
                    tags "Partial"
                }
                // source: agent.py (Ledger, LEDGER_TOOLS; decisions 0009, 0019)
                ledger = component "Ledger tools" "Fixed SQL over the deal ledger, for questions that count. Checks the user's right first." "agent.py, SQLite"
                // planned: a risky, made-up tool; a person confirms a risky action
                mail = component "Mail tool" "Sends a summary by mail, made up for the attack tests. A person confirms each send." "Not built" {
                    tags "Missing"
                }
                // source: gate.py, check() (decisions 0012, 0015, 0019, 0023). Groundedness check: planned.
                gate = component "Exit gate" "Every answer leaves here: real sources, a clean Refusal, no outside address. No groundedness check yet." "gate.py" {
                    tags "Partial"
                }
                // source: llama.py; README.md "Limits" (the serving commands still run on test fakes)
                client = component "Model client" "Talks to the model on localhost only. The commands still use a test fake instead." "llama.py" {
                    tags "Partial"
                }
            }
            // source: README.md "How to run" (container lab-llama), decisions 0013 and 0021 (the same model in a newer file)
            model = container "Model server" "Qwen4-35B-A3B on this machine. No text of the fund leaves it." "llama.cpp, Docker"
            // source: ingest.py, crack.py, chunk.py, contextualize.py, embed.py (decisions 0004, 0005, 0008, 0010, 0016)
            ingest = container "Ingestion job" "Reads six file formats, cuts them into chunks. Works only on what changed." "Python, fastembed"
            // source: ingest.py (.cache/index). A database (PostgreSQL with pgvector, for example) is planned; not chosen yet.
            index = container "Search index" "Chunks with title, vectors and rights. Files today, a database is planned." "JSON files" {
                tags "Store" "Partial"
            }
            // source: gate.py (write_trace, .cache/traces.jsonl). A log of every tool call: planned.
            trace = container "Trace log" "One line per request: who, what was found, what was said. Tool calls not yet." "JSON lines" {
                tags "Store" "Partial"
            }
            // source: evaluate.py, evaluate_answers.py, accept.py, golden.py (decision 0019). A run on each change: planned.
            measure = container "Answer measure" "Asks every golden question, checks what the user would see. Not yet a check on each change." "Python" {
                tags "Partial"
            }
            // source: eval/golden.yaml, golden-large.yaml, golden-large-live.yaml (decision 0014)
            golden = container "Golden sets" "38 and 200 questions with the right answer, the asker, and what must not leak." "YAML in git" {
                tags "Store"
            }
            // source: eval/measures/, accept.py (six thresholds, decision 0019: the verdict of 2026-12-29)
            replies = container "Saved replies" "Every raw reply of the model. Six thresholds say if it is good enough: yes, on conditions." "JSON in git" {
                tags "Store"
            }
        }

        // source: README.md "What the data is", crack.py (manifest.jsonl holds the rights)
        docs = softwareSystem "Fund documents" "SharePoint files, mail, call transcripts and the deal ledger. Made up by a generator." {
            tags "External"
        }
        // source: mcp_client.py (the only client used so far). Planned: Claude on the desktop.
        mcpclient = softwareSystem "MCP client" "Today a small test client of ours. The plan is Claude Desktop. Starts our MCP server." {
            tags "External" "Partial"
        }

        // System level first, so Structurizr does not add implied copies without the Missing tag.
        employee -> rag "Asks in a web chat" "HTTPS" {
            tags "Missing"
        }
        employee -> mcpclient "Asks in Claude Desktop" "Chat" {
            tags "Missing"
        }
        mcpclient -> rag "Calls search_documents" "MCP, stdio"
        maintainer -> rag "Builds, runs and measures" "Command line"
        rag -> docs "Reads files and rights" "Files"

        // Container level.
        employee -> rag.webchat "Asks questions in" "HTTPS" {
            tags "Missing"
        }
        // guess: the web chat gets the token itself. How each channel passes identity is still open.
        rag.webchat -> rag.idp "Signs in with" "OpenID Connect" {
            tags "Missing"
        }
        rag.webchat -> rag.core "Sends question and token" "JSON/HTTPS" {
            tags "Missing"
        }
        mcpclient -> rag.mcp "Calls search_documents" "MCP, stdio"
        rag.mcp -> rag.core "Asks one question" "Python call"
        rag.core -> rag.index "Searches as this user" "Python, in memory"
        rag.core -> rag.model "Asks for a tool or an answer" "HTTP, localhost"
        rag.core -> rag.trace "Writes one line per request" "JSON lines"
        rag.core -> docs "Loads the deal ledger" "xlsx"
        maintainer -> rag.ingest "Runs" "Command line"
        rag.ingest -> docs "Reads files and rights" "Files"
        rag.ingest -> rag.index "Writes chunks, vectors, rights" "JSON files"
        // source: corpus.py, open_corpus() runs ingest.run_pass before it loads the store (decision 0018).
        // The views Containers and Local do not draw it: the Answer Engine has no free side there. The view Ingest does.
        rag.core -> rag.ingest "Starts a pass before it opens the index" "Python call" {
            tags "OnOpen"
        }

        // The measure.
        maintainer -> rag.measure "Runs one path with one seed" "Command line"
        rag.measure -> rag.golden "Reads the questions" "YAML"
        rag.measure -> rag.core "Asks as each asker" "Python call"
        rag.measure -> rag.replies "Saves every reply" "JSON"

        // Component level.
        rag.webchat -> rag.core.api "Sends question and token" "JSON/HTTPS" {
            tags "Missing"
        }
        // guess: the API uses the agent path. The thresholds of decision 0019 are for that path.
        rag.core.api -> rag.core.agent "Passes question and user" "Python call" {
            tags "Missing"
        }
        rag.mcp -> rag.core.answer "Asks one question" "Python call"
        rag.core.agent -> rag.core.search "Runs search_documents" "Python call"
        rag.core.agent -> rag.core.ledger "Runs a counting tool" "Python call"
        rag.core.agent -> rag.core.mail "Asks to send a summary" "Python call" {
            tags "Missing"
        }
        rag.core.agent -> rag.core.gate "Hands over the answer" "Python call"
        rag.core.agent -> rag.core.client "Asks for the next step" "Python call"
        rag.core.answer -> rag.core.search "Finds chunks for the user" "Python call"
        rag.core.answer -> rag.core.gate "Hands over the answer" "Python call"
        rag.core.answer -> rag.core.client "Sends the prompt" "Python call"
        rag.core.search -> rag.core.rights "Checks the rights" "Python call"
        // source: agent.py, ledger_tool() asks rights.has_right before every ledger tool runs
        rag.core.ledger -> rag.core.rights "Checks the right to the ledger" "Python call"
        rag.core.search -> rag.index "Reads chunks and vectors" "In memory"
        rag.core.ledger -> docs "Loads the deal ledger" "xlsx"
        rag.core.client -> rag.model "Sends the conversation" "HTTP, localhost"

        // source: README.md "How to run" (all on one machine), decision 0020 (everything stays on this machine).
        // The other places for a real fund are a table in decision 0020, so they are not drawn.
        local = deploymentEnvironment "Local" {
            machine = deploymentNode "One machine" "GPU with 6 GB, so the model runs mostly on the CPU." "Windows 11" {
                docker = deploymentNode "Docker" "" "Ports on 127.0.0.1 only" {
                    idpInst = containerInstance rag.idp
                    webchatInst = containerInstance rag.webchat
                    modelInst = containerInstance rag.model
                }
                python = deploymentNode "Python environment" "" "Python 3.12, uv" {
                    mcpInst = containerInstance rag.mcp
                    coreInst = containerInstance rag.core
                    ingestInst = containerInstance rag.ingest
                }
                cache = deploymentNode "Folder .cache" "" "Local disk, not in git" {
                    traceInst = containerInstance rag.trace
                    indexInst = containerInstance rag.index
                }
            }
        }
    }

    views {
        systemContext rag "Context" "Who uses the lab and what it reads. Dotted: planned. Dashed: works in part." {
            include *
        }

        container rag "Containers" "What answers a question. The measure and the pass that the engine starts have views of their own. Dotted: planned. Dashed: works in part." {
            include *
            exclude rag.measure rag.golden rag.replies
            exclude "relationship.tag==OnOpen"
        }

        component rag.core "Components-Core" "Inside the Answer Engine. Both paths, the agent and the answer pipeline, leave through one exit gate." {
            include *
            exclude rag.measure rag.webchat docs
        }

        dynamic rag "Ask" "An employee asks in the web chat. Steps 1 to 3 are planned. Step 6: only the measure uses the real model so far." {
            employee -> rag.webchat "Asks a question"
            rag.webchat -> rag.idp "Signs in, gets a token"
            rag.webchat -> rag.core "Sends question, token"
            rag.core -> rag.index "Finds allowed chunks"
            rag.core -> docs "Counts deals from the ledger, if asked"
            rag.core -> rag.model "Gets an answer from what was found"
            rag.core -> rag.trace "Checks the answer, writes one line"
        }

        // source: search.py (visible_to, relevant), bm25.py (search), decisions 0006 and 0018
        dynamic rag.core "FilteredSearch" "Rights first. A hidden chunk gets no score, no place and is not counted. Dashed: works in part." {
            rag.core.answer -> rag.core.search "Passes the question and the user"
            rag.core.search -> rag.core.rights "Asks what this user may see"
            rag.core.search -> rag.index "Counts, scores and ranks only that"
        }

        // source: ingest.py (run_pass), corpus.py (open_corpus), decisions 0008 and 0018
        dynamic rag "Ingest" "How a new, changed or deleted document gets into the index or out of it. A pass starts in two ways." {
            {
                {
                    maintainer -> rag.ingest "Starts a pass by hand"
                }
                {
                    rag.core -> rag.ingest "Starts a pass before it opens the index"
                }
            }
            rag.ingest -> docs "Reads files and rights, skips the unchanged"
            rag.ingest -> rag.index "Updates the chunks"
        }

        dynamic rag "Measure" "How the lab knows if the answers are good enough. One run: one path, one seed." {
            maintainer -> rag.measure "Starts a run"
            rag.measure -> rag.golden "Reads 200 questions and their answers"
            rag.measure -> rag.core "Asks as each asker"
            rag.core -> rag.index "Finds allowed chunks"
            rag.core -> rag.model "Gets the reply of the real model"
            rag.measure -> rag.replies "Saves each reply and its checks"
        }

        deployment rag "Local" "Local" "Where it runs: one machine, no cloud, by decision 0020. Dotted: planned." {
            include *
            exclude "relationship.tag==OnOpen"
        }

        styles {
            // The house look: colours, shapes and lines of every house tag. The c4 scripts write this file.
            // To change a house tag or a colour for this repo only, use "style" in house.json, not this block.
            !include house.styles.dsl
        }
    }
}
