# Architecture decisions

Each one says what was chosen, why, what was turned down, and what would change the decision.
Search numbers are "right page in the top 5", out of 52 questions (26 on the clinic documents, 26 on the
real public ones). They were measured with a small open search model (Universal Sentence Encoder Lite,
512 numbers per text), because it could run where this was built. Measure again with your own model.

## 1. Check every quote with plain code

The AI must give an exact quote for each sentence. Code then checks that the quote is on the cited page and
that every number in the sentence is in the quote. Sentences that fail are dropped.

- **Why:** a wrong dose or temperature that looks sourced is worse than no answer.
- **Turned down:** asking a second AI to judge the first. It costs more, is slower, and can be wrong too.
- **What it can't do:** prove that the AI understood the quote. That is why the page is always shown.

## 2. Let Postgres enforce who can see what

Searches run as a database role that can only read, and row level security hides restricted documents.

- **Why:** a filter in the search code works until someone forgets it once.
- **Turned down:** a `WHERE audience = ...` in every query.
- **Proof:** the tests query the tables directly, without the app's code. With the role removed, they fail.

## 3. One database for everything

Postgres holds the files, the text, the vectors, the users and the log.

- **Why:** permissions cover the vectors too, and a deleted document is gone everywhere at once.
- **Turned down:** a separate vector database. It would need its own copy of the permissions.
- **Would change it:** hundreds of thousands of passages. Every search now looks at all of them, which takes
  about 8 ms for the word search on 562 passages.

## 4. A passage never crosses a page

- **Why:** each citation then has one exact page number, and the highlight is always right.
- **The cost:** a rule that continues on the next page is split. Neighbouring passages on the same page share
  a sentence, but pages do not.

## 5. Write our own word ranking (BM25)

Postgres's built-in ranking doesn't know that "generator" is rarer than "vaccine". On the short clinic
documents this hardly showed. On the real CDC and HIPAA documents it did.

| Word ranking | Clinic, 26 | Public, 26 |
| --- | --- | --- |
| Built in | 20 | 15 |
| BM25, about 20 lines of SQL | 22 | 23 |

- **Turned down:** a search engine such as OpenSearch. It is another server to run and secure.

## 6. Search by words and by meaning, then join the two

Results are joined by position only (reciprocal rank fusion), so two different kinds of score never mix.

| Search | Clinic, 26 | Public, 26 | Held back, 20 |
| --- | --- | --- | --- |
| Words | 22 | 23 | 19 |
| Meaning | 23 | 13 | 17 |
| Both | 25 | 24 | 19 |

- **Why:** "both" finds the most pages. Words catch "Form R-2", and meaning catches "guide dog" for "service
  animal".
- **The honest part:** words alone put the right page first more often (38 of 52, against 29 for both). The AI
  reads all five passages, so finding the page matters more than its position. With this small model, meaning
  search is weak on the long documents. A stronger model may change this, so compare before trusting it.

## 7. Passages of about 700 letters

| Size | Clinic, 26 | Public, 26 | Total |
| --- | --- | --- | --- |
| 350 | 24 | 22 | 46 |
| 700 | 25 | 24 | 49 |
| 1100 | 23 | 22 | 45 |

- **Why:** it scored best, and five passages fit a small model's 4,096-token window.
- **Care:** a gap of 3 or 4 questions is small. Treat this as a sensible default, not a proven best.

## 8. Warn about old documents

Every document can have a year. Answers from documents that are 5 or more years old carry a warning.

- **Why:** the public HIPAA summary is from 2003 and lists fines from that time. The quote is real and the
  page is right, but the answer may be out of date. No quote check can catch that.
- **Turned down:** leaving old documents out. Some are still the official version.

## 9. Any model that speaks the OpenAI format

- **Why:** the same code runs a free model on a laptop or a hosted one, so models can be compared fairly.
- **Turned down:** LangChain and LlamaIndex. The app needs two kinds of request, and writing them directly
  keeps every step easy to read and test.
- **Would change it:** steps that branch, use tools or wait for a person.

## 10. Say "not in the documents" instead of guessing

- **Why:** in a clinic, a guess is a risk. A manager can also see which questions had no answer, and add the
  missing document.
- **The cost:** some questions that could be answered are not. The tests count "wrong" and "no answer"
  separately, so this trade is visible.

## 11. A large hosted model, with a laptop model as backup

- **Why:** a small model on a laptop makes more mistakes, and a free server has too little memory for any model.
- **Chosen:** Cloudflare Workers AI. One free account gives both a search model and large answer models, and it
  says it doesn't train on what you send.
- **Turned down:** services whose free plan trains on the text, and one with no search model.
- **Not proven yet:** which model answers best here. `python -m evals.compare` decides that, not its size.

## 12. Visitors get their own account, and can't change anything

- **Why:** one shared demo login would let strangers read each other's questions, use up each other's limits and
  lock each other out.
- **How:** one click makes a guest account with no password. It is deleted after two days.

## 13. Save answers, and stop at a daily limit

- **Why:** the free AI amount is shared by everyone. Example questions get clicked most, so a saved answer
  helps most there.
- **Care:** a saved answer belongs to one role and one state of the library. Staff never get an answer worked
  out for a manager, and adding or removing a document clears the old ones. Both are tested.

## 14. The server checks Google's signature itself

- **How:** Google hands the browser a signed note. The server checks the signature, who the note is for, who sent
  it, its age, and that the email is confirmed. Then it makes its own sign-in, so Google isn't needed again.
- **Care:** people are matched by Google's permanent ID, because emails can change hands. A Google account is never
  joined to a password login with the same email. Only Gmail and Workspace addresses can be managers, because
  Google only vouches for who owns those.
- **Turned down:** a paid or hosted login service. It would add another account and hide the part worth learning.

## 15. The pages and the API are hosted apart

- **Why:** the free API sleeps. The pages are plain files that don't need it, so the front page opens at once and
  can say that the server is waking up.
- **The cost:** two addresses that must know each other. Only the front end's address may call the API from a
  browser, and `smoke.py` tests that.
- **Same code, one box:** the Dockerfile still includes the pages, so `docker compose up` gives one address.

## 16. Nothing goes live until the container has been used

- **Why:** unit tests don't notice a broken image or a missing file.
- **How:** CI starts the real image, enters as a visitor, asks a question, and tries to delete a document. Render
  only deploys when every check is green.
