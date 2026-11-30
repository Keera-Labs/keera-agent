# GitHub webhook

keera receives GitHub `pull_request` events at `POST /api/github/webhook`. Every delivery must carry a valid `X-Hub-Signature-256` HMAC of the raw body; a missing or wrong signature is rejected with `401`. Verified `ping` and other events return `200` and change nothing.

## Secret

Set the same secret in keera and on the GitHub webhook:

```bash
KEERA_GITHUB_WEBHOOK_SECRET=<random string>
```

Generate one with `openssl rand -hex 32`. While the variable is empty, every delivery is rejected with `401`. Restart keera after changing it.

## Local delivery with `gh webhook forward`

GitHub cannot reach `127.0.0.1`, so forward events with the GitHub CLI:

```bash
gh extension install cli/gh-webhook
gh webhook forward --repo=<owner>/<repo> --events=pull_request \
  --url=http://127.0.0.1:4545/api/github/webhook --secret="$KEERA_GITHUB_WEBHOOK_SECRET"
```

`gh webhook forward` signs each event with `--secret`, so it must equal `KEERA_GITHUB_WEBHOOK_SECRET`.

## Delivery with a tunnel

Create a repository webhook (Settings > Webhooks) with the payload URL `https://<tunnel-host>/api/github/webhook`, content type `application/json`, the same secret, and the `Pull requests` event.

keera only accepts requests whose `Host` header is its own address, so the tunnel must rewrite it, for example `ngrok http 4545 --host-header=rewrite`.
