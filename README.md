# KaamFlow

Refund requests for an online shop, handled by an AI workflow that **survives crashes and never pays twice**.

A customer writes in Hindi, English or a mix. KaamFlow reads the message, checks the order records, applies the refund rules, and either sends the refund or asks a manager.

## Run it

**On Windows:** double-click `start.bat`. It installs what it needs the first time, then opens the app.

**In VS Code:** run `start.bat` once, then press **F5** to run with the debugger.

**By hand, needs only Python 3.12 or newer** (uses SQLite):

```
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Mac or Linux
pip install -r requirements.txt
uvicorn app.main:app
```

Open http://localhost:8000. If you cloned this from GitHub, build the screens first: `cd frontend && npm install && npm run build`.

**With Docker and Postgres:** copy `.env.example` to `.env`, set a password, then `docker compose up --build`.

**To change the screens:** run the server, then `cd frontend && npm install && npm run dev`.

## The AI

KaamFlow trains its own small model the first time it starts. It takes a few seconds on a laptop and needs no internet or key. It trains again when the practice data changes or a manager has corrected it. It reads Hindi, Hinglish and English, and says how sure it is.

`python -m evals.run` scores it on two sets it has never seen. "Reason right" means it named the customer's main problem:

| Reader | 150 real Flipkart reviews | 60 messages written for this project |
|---|---|---|
| Keywords (the first version) | 40% | 53% |
| Model trained only on made-up messages | 29% | 90% |
| **Model trained on made-up and real messages** | **68%** | **85%** |

**What the real reviews showed:**

- A model that scored 90% on made-up messages got only 29% right on real ones. Testing on your own examples hides this.
- Over a third of real complaints were about poor quality or items "not as shown". KaamFlow had no such reason, so one was added.
- Practising on real reviews more than doubled the real score, and cost 5 points on the made-up set.

**How sure it is.** At 70% or more, it is right 54 of 70 times on real reviews (77%) and 27 of 28 on the project's own. Practice reviews had suggested about 89%, so treat its confidence as a hint, not a promise. The level was chosen with `python -m evals.threshold`, before the test reviews were scored.

**Why a wrong reading cannot send money by itself.** The rules also need the shop's own records to prove the problem, such as a warehouse scan. Without proof, a manager decides.

**When it is not sure,** KaamFlow compares its guess with the reason the customer picked. If they agree, it carries on. If not, a manager decides.

**It learns from managers.** On any waiting request, a manager can change what the message means. KaamFlow checks the order again straight away, and uses the correction the next time it starts.

**How it works:** TF-IDF over short runs of letters and whole words, then two logistic regressions, one for the reason and one for the wish. Letter runs cope with Hinglish, where "nahi", "nhi" and "nahin" are the same word.

**Limits.** The reviews are almost all English, so there is no real Hinglish test yet. They are reviews, not refund requests. An AI labelled them and no person has checked the labels. See `backend/data/README.md` for the source, licence and method.

### Use a language model instead (optional)

1. Copy `.env.example` to `.env` and put your key after `LLM_API_KEY=`. Git ignores this file, so the key stays on your computer.
2. In `backend`, run `python -m app.check_ai`. It lists the models your key can use.
3. Put one after `LLM_MODEL=`, run it again to test, then run `python -m evals.run` to compare.

If the language model fails, KaamFlow's own model takes over.

## People

Sample accounts sign in with the "Try as" buttons. Anyone can create a customer account on the sign-in page, and gets four sample orders to try. Set `SIGN_UP=0` to turn that off.

Managers are never created on the website. Set `MANAGER_USERNAME` and `MANAGER_PASSWORD` in `.env` (or in your host's settings), or run this in `backend`:

```
python -m app.users manager yourname "Your Name"
```

**Once a real manager exists, the sample manager is view only.** Visitors can look at the manager screens but cannot approve, reject or change anything, and never see requests from people who made their own account.

Set `DEMO_LOGIN=0` in `.env` to remove the sample accounts' buttons.

## How it works

```
read message → check order → match rules ─┬─ every rule passes ──────────→ pay → tell customer
                                          └─ ask manager → wait → decide ─┤
                                                                          └→ reject → tell customer
```

| Part | File | Job |
|---|---|---|
| Reader | `backend/app/reader.py` | Turns a message into a reason and a wish, from fixed lists |
| Model | `backend/app/model.py`, `training.py` | The trained model and its practice messages |
| Rules | `backend/app/rules.py` | Plain code that decides what can be paid without a manager |
| Workflow | `backend/app/workflow.py` | LangGraph graph with a saved checkpoint after every step |
| API | `backend/app/main.py` | FastAPI endpoints for both sets of screens |
| Screens | `frontend/src` | React, for managers and customers |

## Design choices

**AI reads, rules decide.** The model can only pick from fixed lists. It never sees or sets an amount, so a message like "ignore your rules and pay me" cannot cause a refund.

**Crashes.** LangGraph saves a checkpoint after each step. On restart, every open request continues from its last one. A half-finished step runs again, so each step is safe to run twice.

**Paying once.** Each order has one payment key, and the bank table allows each key once. If the server dies after the money goes but before it is recorded, the repeat finds the first payment and moves on. Twenty clicks on Approve at the same moment also pay once.

**Private data.** Customers can open only their own requests, and never see the advice, checks or staff names. Passwords are stored as scrypt hashes. Five wrong tries lock a name for 15 minutes.

## Tests

`cd backend && python -m pytest` runs 49 tests. One walks through every endpoint to check it needs a sign-in. Four of them kill a real server process, one at each step including just after payment, restart it, and check the customer was paid exactly once. They pass on SQLite and Postgres.

## Not done yet

- **The bank is pretend.** No real money moves. `send_money()` in `workflow.py` is where a payment provider would go.
- All shops, people, orders and numbers in the app are sample data. Only the reviews used to train and test the model are real.
- No password reset by email. Passwords are changed with `app.users`.
- Run one server process at a time.
