# Use Open Notebook on Your Phone (Tailscale)

Reach your own Open Notebook from your phone, privately, and install it to the home screen like an app. [Tailscale](https://tailscale.com/) connects your devices in a private network (a *tailnet*); `tailscale serve` gives Open Notebook an `https://` address that only your own devices can open. Phone browsers need HTTPS to install a web app, which is why plain `http://<ip>:8502` isn't enough.

Nothing here opens Open Notebook to the internet. Don't use `tailscale funnel`, which does.

---

## 1. Keep Open Notebook on this machine only

Open Notebook should listen on `127.0.0.1` and require a password:

- `scripts/run-local.sh` already does both (it refuses to start without `OPEN_NOTEBOOK_PASSWORD`).
- The Linux download bundle opens no port by default. Run `./notebook-plus browser on` once: it then listens on `127.0.0.1:8502`, with the password `./notebook-plus password` shows. `browser off` closes the port again.
- With Docker Compose, bind the ports to `127.0.0.1` (`"127.0.0.1:8502:8502"` and `"127.0.0.1:5055:5055"`) and set `OPEN_NOTEBOOK_PASSWORD` in `.env`. See [Docker Compose](../1-INSTALLATION/docker-compose.md#step-3-decide-who-can-reach-it).

## 2. Serve it on your tailnet

Install Tailscale on the computer running Open Notebook and on your phone, and sign in to the same tailnet on both. Turn on **HTTPS certificates** for the tailnet once, in the Tailscale admin console under **DNS**. Then, on the computer:

```bash
tailscale serve --bg 8502
```

(Use the web UI's port: 8502 for the download bundles, `scripts/run-local.sh start` and Docker, 3000 for `scripts/run-local.sh dev`.)

Tailscale prints the address, for example `https://studio.tail1234.ts.net`. `tailscale serve status` shows it again; `tailscale serve --https=443 off` stops serving.

Only port 8502 needs to be served: it carries the web UI and the API, so the phone never talks to port 5055.

## 3. Open it and install it

On the phone, open the `https://…ts.net` address and sign in with your password.

- **iPhone or iPad (Safari):** **Share → Add to Home Screen**.
- **Android (Chrome):** the **⋮** menu → **Install app** (or **Add to Home screen**).

The installed app opens full screen, without the browser bar. It always loads your notebooks live from the computer: nothing is stored on the phone, so it needs the connection. If the computer is off or Tailscale is disconnected, it shows a short "Can't reach Open Notebook" page with a **Try again** button.

## On a phone

At phone width the menu folds into the **☰** button at the top left. In a notebook, **Sources**, **Notes** and **Chat** are tabs. Flashcards flip with a tap, quizzes are one question per screen, mind maps pan and zoom with your fingers, and slide decks step through with **Previous** and **Next**.

## Troubleshooting

| Problem | Fix |
|---|---|
| The address doesn't load | Check that Tailscale is connected on both devices (`tailscale status`) and that Open Notebook runs (`scripts/run-local.sh status`). |
| "HTTPS isn't enabled" from `tailscale serve` | Turn on HTTPS certificates in the admin console (DNS page). |
| No **Install app** option | Open the `https://` address, not an `http://` one, and reload once after the first visit. |
| Signed out every time | Your phone's browser may be clearing site data for the address; allow it to keep data. |
