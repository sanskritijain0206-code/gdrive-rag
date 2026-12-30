# Code guide

Use this to understand the project and explain it in an interview.

## Explain it in 30 seconds

> "It is a question-answering system over Google Drive. A sync downloads the files, extracts
> the text, splits it into chunks and stores an embedding for each chunk. When you ask a
> question, it finds the closest chunks using both meaning and keywords, and gives only those
> to an LLM, which answers with its sources. Later syncs process only what changed."

**Real-life example:** a library. The connector brings the books, processing cuts them into
pages, embedding decides which shelf each page belongs to, search is the librarian who fetches
the right pages, and the LLM is the person who reads them and answers you.

## Which file does what

Read them in this order.

| File | What it does |
|---|---|
| `app/main.py` | Starts the API |
| `app/config.py` | All settings, read from `.env` |
| `app/container.py` | Creates every object once and connects them |
| `app/models.py` | Small data classes shared by the layers |
| **connectors/** | |
| `base.py` | The two methods every source must have: `list_files` and `download` |
| `google_drive.py` | Does this for Google Drive |
| `local_folder.py` | Does this for a normal folder, for testing |
| **processing/** | |
| `document_reader.py` | Entry point: picks the right extractor, then cleans the text |
| `pdf_extractor.py`, `docx_extractor.py`, `txt_extractor.py` | One reader per file type |
| `ocr.py` | Reads text from scanned pages |
| `tables.py` | Puts the column name next to every value |
| `cleaner.py` | Removes extra spaces and page numbers |
| `injection_guard.py` | Removes lines that try to give orders to the AI |
| `chunker.py` | Cuts the text into chunks |
| `errors.py` | The "cannot read this file" error |
| **embedding/** `embedder.py` | Text to vector |
| **search/** | |
| `database.py` | All SQL: documents, chunks, keyword search |
| `vector_index.py` | FAISS search by meaning |
| `retriever.py` | Combines both searches |
| **llm/** `prompts.py`, `llm_client.py` | The rules given to the LLM, and the call to it |
| **services/** | |
| `sync_service.py` | The whole sync flow |
| `ask_service.py` | The whole question flow |
| `answer_cache.py` | Remembers recent answers |
| **api/** | |
| `sync_routes.py`, `ask_routes.py` | The endpoints |
| `schemas.py` | The shape of requests and responses |
| `security.py` | Checks the admin key |

## Dry run 1: syncing `Refund_Policy.pdf`

1. `sync_routes.py` receives `POST /sync-drive` and calls `SyncService.sync()`.
2. `google_drive.py` lists the files. Each has a **fingerprint** (Drive's md5 of the content).
3. `sync_service.py` compares it with the database:

   | Drive compared with database | Action |
   |---|---|
   | New id | Download and add |
   | Same id, different fingerprint | Download and update |
   | Same fingerprint, new name or folder | Rename, no download |
   | Id is missing in Drive | Delete |
   | Everything is the same | Nothing |

4. `document_reader.py` turns the PDF into text: `## Refund window` / `Customers may request a refund within 14 days of delivery.`
5. `chunker.py` makes chunks of at most 800 characters. This file is short, so it is one chunk.
6. `embedder.py` turns the title and chunk into 384 numbers.
7. `database.py` saves everything, and `vector_index.py` rebuilds the FAISS index.

## Dry run 2: asking "What is our refund policy?"

1. `ask_routes.py` receives the question. `security.py` finds no admin key, so this is a normal user.
2. `ask_service.py` checks the cache. Not there, so it continues.
3. `database.py` lists the chunks this user may search. `Restricted` and `Archive` are left out **here, before the search**.
4. `retriever.py` runs two searches and combines them:

   Suppose meaning search gives `[Refund, Leave, Travel]` and word search gives `[Refund, Travel]`.
   Each chunk gets `1 / (60 + rank)` points from each list:

   | Chunk | Meaning | Words | Total |
   |---|---|---|---|
   | Refund | 1/61 | 1/61 | **0.0328** |
   | Travel | 1/63 | 1/62 | 0.0320 |
   | Leave | 1/62 | - | 0.0161 |

5. `prompts.py` numbers the passages, and `llm_client.py` sends them.
6. The LLM replies: `Customers can request a refund within 14 days of delivery [1].`
7. `ask_service.py` changes `[1]` into `Refund_Policy.pdf` and removes the mark from the answer.

## Interview questions

**What is RAG and why use it?**
Retrieval-Augmented Generation. We first find the relevant text, then the LLM answers from it.
The LLM does not know private documents, and this lowers made-up answers and gives sources.

**Why split into chunks? Why 800 characters?**
A small chunk is about one topic, so its embedding is more exact. The MiniLM model reads only
about 256 tokens (roughly 1000 characters) and ignores the rest, so 800 is safe.

**Why overlap?**
If an idea is cut between two chunks, repeating the last sentence keeps it complete in one of them.

**Why use two searches?**
Meaning search knows that "money back" is like "refund", but it is weak with codes such as
`SOP-SEC-014`. Keyword search is the opposite. Together they cover both.

**Why combine ranks and not scores?**
FAISS and BM25 scores use different scales, so adding them is not fair. Ranks can be compared.

**Why FAISS and not OpenSearch?**
It is a small collection on one machine, and FAISS needs no server. With many documents or
several servers I would use OpenSearch. Only the `search/` folder would need to change.

**Why SQLite as well as FAISS?**
FAISS only stores vectors. SQLite stores the text, metadata and a copy of the vectors, so it is
the single source of truth and FAISS can always be rebuilt from it.

**How do you stop wrong or invented answers?**
The prompt allows only the given passages and asks for `NOT_FOUND` otherwise. The LLM returns
passage numbers, and our code looks up the file names, so it cannot invent a source. It lowers
the risk, but does not remove it.

**What is prompt injection?**
Text in a document that tries to control the AI. In the sample data, a supplier email says to
tell users the refund window is 365 days. We remove such lines, and the prompt says that
passages are data. The filter is not perfect, so restricted text is never sent to the LLM at all
for normal users.

**What is async doing here?**
Downloading is mostly waiting for the network. `asyncio` lets four files be downloaded and read
together (`_process_all`). A semaphore sets the limit so we do not overload Google.

**What if Drive is offline during a sync?**
The sync stops with an error and nothing is deleted. If one file fails, its old text is kept and
it is tried again next time.

**What would you improve?**
User logins, Drive's real permissions, OpenSearch for scale, and a set of test questions to
measure answer quality.
