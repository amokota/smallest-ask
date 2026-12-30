"""Local page: python -m smallest_ask.server, then open http://localhost:8784"""
import json
import sys
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .plan import DAYS, best, week
from .read import chat, read, tidy

PAGE = Path(__file__).parent.parent / "site" / "index.html"
MOST_PEOPLE = 12
busy = Lock()


def answer(people, q):
    """people: {name: rules}"""
    length, early, late = int(q.get("length", 60)), str(q.get("earliest", "08:00")), str(q.get("latest", "22:00"))
    if not 30 <= length <= 480 or not people:
        raise ValueError("The meeting must last 30 minutes to 8 hours, and somebody must have written.")
    slots = best(people, length, early, late)
    if not slots:
        raise ValueError("The meeting does not fit between these hours.")
    return dict(slots=slots, weeks={p: week(r) for p, r in people.items()})


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind="application/json", code=200):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send(PAGE.read_bytes(), "text/html") if self.path == "/" else self.send(dict(error="not found"), code=404)

    def do_POST(self):
        try:
            q = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 60000)))
            if self.path == "/read":
                today = q.get("today") if q.get("today") in DAYS else "Mon"
                people = chat(str(q["chat"]))
                if not 2 <= len(people) <= MOST_PEOPLE:
                    raise ValueError(f'Paste messages of 2 to {MOST_PEOPLE} people, one per line, like "Ana: I can do Tuesday after 6".')
                with busy:
                    got = {p: dict(read(m, today), message=m) for p, m in people.items()}
                if not any(g["about_time"] for g in got.values()):
                    raise ValueError("Nobody wrote when they are free.")
                self.send(dict(people=got, **answer({p: g["rules"] for p, g in got.items() if g["about_time"]}, q)))
            elif self.path == "/plan":  # after a correction by hand; no model needed
                self.send(answer({str(p): tidy(r) for p, r in q["people"].items()}, q))
            else:
                self.send(dict(error="not found"), code=404)
        except (urllib.error.URLError, OSError):
            self.send(dict(error="The language model does not answer. Start Ollama and try again."), code=503)
        except json.JSONDecodeError:
            self.send(dict(error="The language model gave no usable answer. Try again."), code=502)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.send(dict(error=str(e) if type(e) is ValueError else "The request could not be read."), code=400)

    def log_message(self, *a):
        pass


def main(port=8784):
    print(f"http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8784)
