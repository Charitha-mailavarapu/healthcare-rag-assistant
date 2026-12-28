# Put it online for free

Four free accounts, checked on 28 December 2026. Free plans change, so read the linked pages first.

| Part | Service | What the free plan gives |
| --- | --- | --- |
| Pages | [Render static site](https://render.com/docs/static-sites) | Free. Shares a monthly traffic and build allowance with the API. |
| API | [Render](https://render.com/docs/free) | 750 hours a month. Sleeps after 15 quiet minutes, then takes about a minute to wake. |
| Database | [Neon](https://neon.com/faqs/managed-postgres-databases-free-tier) | 1 GB with pgvector. Data stays when the app sleeps. |
| Google sign-in | [Google Cloud](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) | A client ID. It is not a secret. |
| AI | [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) | 10,000 "neurons" a day, reset at midnight UTC. |

Cloudflare says it [does not train on what you send](https://developers.cloudflare.com/workers-ai/privacy/).

## How many questions is that?

`gpt-oss-120b` was measured on the 60 test questions on 28 December 2026. A question sent about 900 tokens and got
back about 90. The other two are estimates from the price list, so watch the real numbers in your dashboard.

| Answer model | Neurons per question | Questions a day |
| --- | --- | --- |
| `@cf/openai/gpt-oss-120b` | 37, measured | about 270 |
| `@cf/google/gemma-4-26b-a4b-it` | about 30 | about 350 |
| `@cf/qwen/qwen3-30b-a3b-fp8` | about 25 | about 400 |

A failed first try is asked again, which costs double. `DAILY_AI_QUESTIONS=120` leaves room for that: even if
every question needs a second try, that is about 8,900 neurons. The same question asked twice uses the AI once.

## Steps

Never type a password, token or key into a file that gets committed, or into a chat. If any service asks for a
card, stop and check, because this setup shouldn't need one.

1. **Measure first.** Set up Cloudflare in `backend/.env`, run the evals and choose the models. The evals and the
   live site share one daily amount. If you choose other models, change `EMBED_MODEL`, `EMBED_SIZE` and
   `LLM_MODEL` in `render.yaml`.
2. **GitHub:** push the project and open the Actions tab. Wait until all three jobs are green. Render won't deploy
   before that.
3. **Neon:** make a project in **AWS US East (Ohio)**, next to the API (`region: ohio` in `render.yaml`). Neither
   region can be changed later. Then copy the **direct** connection string, not the pooled one: Connect, and turn
   **Connection pooling** off.
4. **Google Cloud:** make a project and open Google Auth Platform.
   - Fill in the app name and your email, and choose **External**.
   - Under Clients, create a client of type **Web application**.
   - Under **Authorized JavaScript origins** add `http://localhost`, `http://localhost:5173` and
     `https://healthcare-rag-assistant.onrender.com`. No slash at the end.
   - Copy the client ID. You don't need the client secret.
   - Under Audience, publish the app. While it is in testing, only the test users you list can sign in.
5. **Render:** New, Blueprint, choose the GitHub repo. It reads `render.yaml` and asks for these:

| Setting | Value |
| --- | --- |
| `DATABASE_URL` | from Neon (secret) |
| `DEMO_PASSWORD` | your own manager password (secret) |
| `EMBED_API_KEY`, `LLM_API_KEY` | from Cloudflare (secret) |
| `EMBED_BASE_URL`, `LLM_BASE_URL` | the same as in your `.env` |
| `GOOGLE_CLIENT_ID` | from step 4 |
| `MANAGER_EMAILS` | your own Gmail address |
| `ALLOWED_ORIGINS` | `https://healthcare-rag-assistant.onrender.com` |
| `VITE_API_URL` | `https://healthcare-rag-api.onrender.com` |

6. **Check the two addresses.** If a name was taken, Render adds letters to it. Then correct `ALLOWED_ORIGINS`,
   `VITE_API_URL` and the origin in Google. `VITE_API_URL` is built into the pages, so redeploy the static site
   after changing it.

The first start reads all 10 documents, so it is slower. Later starts skip that.

## Check the live site

```bash
python3 backend/smoke.py https://YOUR-API.onrender.com --site https://YOUR-SITE.onrender.com
```

Or save both addresses in GitHub as the variables `API_URL` and `SITE_URL`, and run "Check live site" from the
Actions tab. Then check by hand what a script can't:

- [ ] Sign in with Google works in a private window, and your own Gmail opens as a manager.
- [ ] Another Google account opens as staff, with no Activity page.
- [ ] Two visitors don't see each other's questions.
- [ ] Deleting an account works, and signing in again starts with no questions.
- [ ] The visitor address is right. Render says nothing official about `CF-Connecting-IP`, though people report
      it works. Press "Look around" 10 times on a laptop. The 11th should be refused there, but still work on a
      phone using mobile data. Then try again on the laptop with a made-up address, which must also be refused:
      `curl -X POST https://YOUR-API/api/guest -H "CF-Connecting-IP: 203.0.113.9" -H "Content-Type: application/json" -d '{"role":"staff"}'`
      If the made-up address gets in, the header can be faked. Set `CLIENT_IP_HEADER` to nothing and find
      another way before sharing the link.
- [ ] No key or password is in the repo, the page source or the logs.
