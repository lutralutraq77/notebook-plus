# Reverse Proxy Configuration

Run Open Notebook behind nginx, Caddy, Traefik or a hosting platform, with your own domain and HTTPS.

---

## How It Works

The image runs one web process, the API, which also serves the built interface. It listens on two ports, 8502 and 5055, and both serve both. There is no separate frontend server.

So a reverse proxy only needs to reach **port 8502**:

```
Browser ──HTTPS──> Reverse proxy ──> :8502 (interface and /api/*)
```

### How the browser finds the API

The browser calls the API at the address it loaded the interface from, so **nothing needs setting behind a reverse proxy**. A page opened at `https://notebook.example.com` calls `https://notebook.example.com/api/...`.

Set `API_URL` only when the API has a *different* public address, for example [its own subdomain](#api-on-its-own-subdomain). Leave out `/api`. The interface reads it from `GET /config` on every load, so `docker compose up -d` is enough to apply a change. An `API_URL` from an earlier version that points at your public URL still works; you can also remove it.

All variables mentioned here are listed in the [Environment Reference](environment-reference.md#network-ports-and-urls).

---

## Nginx

```nginx
server {
    listen 443 ssl http2;
    server_name notebook.example.com;

    ssl_certificate     /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;

    # Uploads: match OPEN_NOTEBOOK_MAX_UPLOAD_SIZE_MB (default 100)
    client_max_body_size 100M;

    location / {
        proxy_pass http://open_notebook:8502;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';

        # Long-running requests (chat with slow models, transformations)
        proxy_read_timeout 600s;
        proxy_send_timeout 600s;
    }
}

server {
    listen 80;
    server_name notebook.example.com;
    return 301 https://$server_name$request_uri;
}
```

`open_notebook` is the compose service name; use `127.0.0.1` if nginx runs on the host instead of in the same compose project.

### Compose example with nginx

Add an `nginx` service next to the `surrealdb` and `open_notebook` services of the [shipped docker-compose.yml](https://github.com/lfnovo/open-notebook/blob/main/docker-compose.yml), and stop publishing the app ports to the outside:

```yaml
services:
  open_notebook:
    image: lfnovo/open_notebook:v1-latest
    environment:
      - OPEN_NOTEBOOK_ENCRYPTION_KEY=<generated-key>
      - OPEN_NOTEBOOK_PASSWORD=<generated-password>
      # plus the SURREAL_* variables from the shipped file
    ports:
      - "127.0.0.1:8502:8502"   # local access only; nginx uses the compose network
    volumes:
      - ./notebook_data:/app/data

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - ./ssl:/etc/nginx/ssl:ro
    depends_on:
      - open_notebook
```

Replace `<generated-key>` and `<generated-password>` with values you generate yourself, for example with `openssl rand -hex 32` (on Windows, see [Set your encryption key](../1-INSTALLATION/docker-compose.md#step-2-set-your-encryption-key)). Don't reuse an example value.

---

## Caddy

```caddy
notebook.example.com {
    request_body {
        max_size 100MB
    }
    reverse_proxy open_notebook:8502 {
        transport http {
            read_timeout 600s
            write_timeout 600s
        }
    }
}
```

Caddy obtains and renews certificates automatically.

---

## Traefik

```yaml
services:
  open_notebook:
    image: lfnovo/open_notebook:v1-latest
    # plus the environment from the shipped docker-compose.yml
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.notebook.rule=Host(`notebook.example.com`)"
      - "traefik.http.routers.notebook.entrypoints=websecure"
      - "traefik.http.routers.notebook.tls.certresolver=myresolver"
      - "traefik.http.services.notebook.loadbalancer.server.port=8502"
    networks:
      - traefik-network
```

Raise the response timeout in Traefik's static configuration so long requests aren't cut off:

```yaml
# traefik.yml
serversTransport:
  forwardingTimeouts:
    responseHeaderTimeout: 600s
```

---

## Coolify and similar platforms

1. Deploy the [Docker Compose](../1-INSTALLATION/docker-compose.md) setup.
2. Point the platform's domain at port **8502** of the `open_notebook` service.
3. Enable HTTPS in the platform.

---

## Exposing the API to other clients

Scripts and integrations use the same public URL as the browser (`https://notebook.example.com/api/...`).

### API on its own subdomain

Serve the UI at `notebook.example.com` and the API at `api.notebook.example.com`: proxy the first to port 8502 and the second to port 5055, and set `API_URL=https://api.notebook.example.com`. The browser then calls a different origin, so if you restrict `CORS_ORIGINS`, include `https://notebook.example.com`.

---

## Access from other machines without a proxy

On a LAN you can skip the proxy. Publish port 8502 and open `http://<server-ip>:8502`:

```bash
# On the server, if a firewall is active: allow only your LAN (adjust the subnet)
sudo ufw allow from 192.168.1.0/24 to any port 8502 proto tcp
```

Without a reverse proxy, traffic is plain HTTP, including the password header. Only do this on a network you trust, set `OPEN_NOTEBOOK_PASSWORD`, and never open these ports to the internet. Docker publishes ports through its own iptables rules, which can bypass UFW; to keep a port private, bind it to `127.0.0.1` in `docker-compose.yml` instead.

---

## Timeouts

The web UI waits up to 10 minutes for an API response (without limit for a study output, which reads [long documents](../3-USER-GUIDE/study-outputs.md#long-documents) in parts), and each model call is limited by `ESPERANTO_LLM_TIMEOUT` (180 seconds by default). Set proxy read timeouts to at least 600 seconds so the proxy is never the first to give up. Common proxy defaults (60 seconds for nginx) cut off slow chat answers and transformations with `502`/`504` errors or `socket hang up` in the browser.

For slow models, raise `ESPERANTO_LLM_TIMEOUT` (keep it below 600). See [Environment Reference → Timeouts](environment-reference.md#timeouts).

---

## Upload size (413 errors)

Two limits apply to uploads from the UI, and the smallest wins:

| Limit | Default | Where to change it |
|-------|---------|--------------------|
| Your reverse proxy | nginx: 1 MB | `client_max_body_size`, Caddy `request_body max_size`, Traefik buffering middleware |
| API | 100 MB | `OPEN_NOTEBOOK_MAX_UPLOAD_SIZE_MB` |

When the proxy rejects a file, the response doesn't come from Open Notebook, so it has no CORS headers and the browser reports a CORS error with status 413. When the API rejects it, the message is `Request body exceeds the maximum allowed upload size`. To upload files larger than 100 MB, raise both.

Traefik example (dynamic file configuration):

```yaml
http:
  middlewares:
    large-body:
      buffering:
        maxRequestBodyBytes: 104857600  # 100 MB
```

A middleware does nothing until a router uses it. Attach it to the router from the [Traefik](#traefik) example:

```yaml
    labels:
      - "traefik.http.routers.notebook.middlewares=large-body@file"
```

(Or define it with labels too: `traefik.http.middlewares.large-body.buffering.maxRequestBodyBytes=104857600` plus `traefik.http.routers.notebook.middlewares=large-body`.)

Kubernetes ingress-nginx: annotation `nginx.ingress.kubernetes.io/proxy-body-size: "100m"`.

---

## Troubleshooting

### "Unable to Connect to API Server"

The UI loaded but its first API call failed. The overlay's **Show Technical Details** shows the **Attempted URL**.

- Attempted URL is not the address you opened → `API_URL` is set to something else. Check with `docker compose exec open_notebook printenv API_URL`, remove it, then `docker compose up -d`.
- Attempted URL is `http://...` on an HTTPS page → the browser blocks it as mixed content. Remove `API_URL`, or set it with `https://`.
- Attempted URL looks right → test it: `curl https://notebook.example.com/api/config`. A healthy instance answers without a password:

```json
{"version": "1.15.0", "latestVersion": "1.15.0", "hasUpdate": false, "dbStatus": "online"}
```

If that fails, the proxy isn't reaching port 8502, or the container isn't running (`docker compose ps`, `docker compose logs open_notebook`).

### "Database Connection Failed"

The proxy and API are fine; the API can't reach SurrealDB. See [Connection Issues](../6-TROUBLESHOOTING/connection-issues.md#database-connection-failed).

### 502 Bad Gateway

- The container isn't running or is still starting: `docker compose ps`, `docker compose logs open_notebook`.
- The proxy can't resolve `open_notebook`: it must be on the same Docker network, or use `127.0.0.1:8502` from the host.

### CORS errors in the browser console

- Status 413 alongside the CORS error → an upload hit a size limit; see [Upload size](#upload-size-413-errors).
- You set `CORS_ORIGINS` → the origin in your address bar must be in it, exactly (scheme, host and port).
- `API_URL` points at a different origin than the page (another port or subdomain) and the request fails for another reason (502, timeout) → the error page from the proxy has no CORS headers. Fix the underlying error.

### `{"detail": "Missing authorization header"}`

`OPEN_NOTEBOOK_PASSWORD` is set and the request had no `Authorization: Bearer <password>` header. Expected when you open an API URL such as `/api/notebooks` in the browser. Log in through the UI, or send the header from scripts. (`/api/config` and `/health` never require it.)

### Browser console logs

The `[Config]` messages in the browser console only appear in development builds (`npm run dev`). Otherwise use the **Attempted URL** in the error overlay.

---

## Checklist

1. HTTPS in front, app ports bound to `127.0.0.1` or not published.
2. `API_URL` unset, unless the API has its own public address.
3. Proxy timeouts of at least 600 seconds.
4. Proxy body limit matching `OPEN_NOTEBOOK_MAX_UPLOAD_SIZE_MB`.
5. `OPEN_NOTEBOOK_PASSWORD` set, and `CORS_ORIGINS` set to your domain.
6. Secrets kept out of version control: put them in an untracked `docker-compose.override.yml` (see `docker-compose.override.yml.example`) or an uncommitted `env_file:`.

---

## Related

- [Security Configuration](security.md) — password, CORS, hardening
- [Environment Reference](environment-reference.md) — all variables
- [Connection Issues](../6-TROUBLESHOOTING/connection-issues.md) — when the UI can't reach the API
- [Docker Compose installation](../1-INSTALLATION/docker-compose.md)
