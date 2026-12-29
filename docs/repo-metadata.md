# Repo description and topics (owner action)

The build environment has no GitHub CLI (`gh` is not installed) and no GitHub
credentials are stored or allowed there, so the repository description and
topics below were **prepared but not applied** by the agent. Apply them once
from a machine with `gh` logged in, or paste the description and topics in the
GitHub web UI (repo **Settings** → **General** → Description / Topics; the
topics box is on the repo page next to "About").

## Description

```
Voice note -> priced BOQ variation -> client approval link -> evidence in Box. FastAPI + SQLite on a Fly.io Sprite, built for small builders everywhere (Nigerian site proof).
```

## Topics

```
fastapi sqlite python sprites fly-io voice-notes deepgram gemini gemini-api pinecone box-api construction-tech boq quantity-surveying small-business nigeria approvals hackathon
```

## Apply with GitHub CLI

```bash
gh repo edit Skylord1222A/Oga-Said- \
  --description "Voice note -> priced BOQ variation -> client approval link -> evidence in Box. FastAPI + SQLite on a Fly.io Sprite, built for small builders everywhere (Nigerian site proof)." \
  --add-topic fastapi \
  --add-topic sqlite \
  --add-topic python \
  --add-topic sprites \
  --add-topic fly-io \
  --add-topic voice-notes \
  --add-topic deepgram \
  --add-topic gemini \
  --add-topic gemini-api \
  --add-topic pinecone \
  --add-topic box-api \
  --add-topic construction-tech \
  --add-topic boq \
  --add-topic quantity-surveying \
  --add-topic small-business \
  --add-topic nigeria \
  --add-topic approvals \
  --add-topic hackathon
```

Verify (anonymous read of the public repo):

```bash
curl -s https://api.github.com/repos/Skylord1222A/Oga-Said- | python -c "import json,sys; d=json.load(sys.stdin); print(d.get('description')); print(d.get('topics'))"
```

Expected: the description above and the 18 topics.

## Why these words

- **Small builders everywhere** — anyone who quotes extras from a priced
  contract list needs the same loop: hear it, price it in the contract's own
  unit, get the client's yes, keep the evidence. Nothing in the app is
  Nigeria-specific except the currency (NGN, integer kobo) and the Pidgin /
  trade-slang matching that was proven on Nigerian site voice notes.
- **Nigerian site proof** — the 10-builder validation, the real-voice kill
  test (8/10) and the live E2E runs on Nigerian building terms; see README and
  `docs/proofs.md`.
