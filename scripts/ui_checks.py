"""Behaviour checks for the web app, run in a real (headless) Chrome.

    ONTOMEM_HOME=/tmp/ontomem-ui ONTOMEM_REGISTER_PER_HOUR=500 uvicorn ontomem.backend.app:app --port 8000   # throwaway data: the checks write to it
    pip install playwright && python scripts/ui_checks.py --base http://localhost:8000 [--only name]

Each check runs in its own browser context with a freshly registered user (or the first demo account).
The exit status is the number of failed checks.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid

from playwright.sync_api import Page, Route, expect, sync_playwright

CHECKS = []
TOKEN = "ontomem.token"
MOBILE = {"width": 375, "height": 812}


def check(**ctx):
    """Register a check. ``user``: new | demo | none; everything else is passed to the browser context."""
    def deco(fn):
        CHECKS.append((fn, ctx))
        return fn
    return deco


def ensure(cond, msg="") -> None:
    if not cond:
        raise AssertionError(msg)


class Ui:
    def __init__(self, page: Page, base: str) -> None:
        self.p, self.base, self.username = page, base, ""
        self.problems: list[str] = []
        page.on("pageerror", lambda e: self.problems.append(str(e)))

    def call(self, method: str, path: str, body=None):
        return self.p.evaluate(
            """async ([m, p, b, k]) => { const r = await fetch(p, {method: m, headers: {'Content-Type': 'application/json',
               Authorization: 'Bearer ' + localStorage.getItem(k)}, body: b ? JSON.stringify(b) : undefined}); return r.json() }""",
            [method, path, body, TOKEN])

    def register(self) -> str:
        name = "u" + uuid.uuid4().hex[:10]
        return self.call("POST", "/api/auth/register", {"username": name, "password": "secret12"})["token"]

    def sign_in(self, kind: str) -> None:
        self.p.goto(self.base)
        if kind == "none":
            return
        if kind == "demo":
            d = self.call("GET", "/api/auth/demo-accounts")[0]
            tok = self.call("POST", "/api/auth/login", {"username": d["username"], "password": d["password"]})["token"]
        else:
            tok = self.register()
        self.p.evaluate("([k, t]) => localStorage.setItem(k, t)", [TOKEN, tok])
        self.username = self.call("GET", "/api/auth/me")["username"]

    def go(self, path: str) -> None:
        self.p.goto(self.base + path)
        self.p.wait_for_selector("h1")

    def say(self, text: str) -> None:
        self.p.get_by_label("Message", exact=True).fill(text)
        self.p.keyboard.press("Enter")

    def remember(self, *texts: str) -> None:
        for i, t in enumerate(texts):
            self.call("POST", "/api/chat", {"text": t, "ts": f"2026-0{i + 1}-01T12:00:00"})

    def overflow(self) -> int:
        return self.p.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


def boom(route: Route) -> None:
    route.fulfill(status=500, content_type="text/plain", body="Internal Server Error")


# ------------------------------------------------------------------ session
@check(user="new")
def server_error_does_not_sign_out(u: Ui):
    u.p.route("**/api/auth/me", boom)
    u.p.goto(u.base + "/chat")
    expect(u.p.get_by_text("Can’t reach the server")).to_be_visible(timeout=3000)
    ensure(u.p.evaluate("k => localStorage.getItem(k)", TOKEN), "token was thrown away")
    u.p.unroute("**/api/auth/me")
    u.p.get_by_role("button", name="Try again").click()
    expect(u.p.get_by_role("heading", name="Chat", exact=True)).to_be_visible()


@check(user="new")
def expired_session_says_so(u: Ui):
    u.go("/chat")
    u.p.evaluate("k => localStorage.setItem(k, 'expired')", TOKEN)
    u.p.get_by_role("link", name="Slot timeline").click()
    expect(u.p.get_by_text("Your session has ended")).to_be_visible(timeout=3000)


@check(user="new")
def other_tab_switching_account_is_followed(u: Ui):
    u.go("/chat")
    other = u.p.context.new_page()
    other.goto(u.base)
    o = Ui(other, u.base)
    tok = o.register()
    other.evaluate("([k, t]) => localStorage.setItem(k, t)", [TOKEN, tok])
    name = o.call("GET", "/api/auth/me")["username"]
    expect(u.p.locator(".side .who")).to_contain_text(name, timeout=3000)


@check(user="none")
def form_errors_are_sentences(u: Ui):
    u.p.route("**/api/auth/login", lambda r: r.fulfill(status=422, content_type="application/json", body=json.dumps(
        {"detail": [{"loc": ["body", "username"], "msg": "String should have at most 32 characters", "type": "x"}]})))
    u.p.get_by_label("Username").fill("someone")
    u.p.get_by_label("Password").fill("secret12")
    u.p.get_by_role("button", name="Sign in", exact=True).click()
    expect(u.p.get_by_role("alert")).to_have_text("username: String should have at most 32 characters", timeout=3000)
    u.p.get_by_role("button", name=re.compile("Create an account")).click()
    expect(u.p.get_by_role("alert")).to_have_count(0)


@check(user="none")
def register_and_sign_out(u: Ui):
    name = "r" + uuid.uuid4().hex[:8]
    u.p.get_by_role("button", name=re.compile("Create an account")).click()
    u.p.get_by_label("Username").fill(name)
    u.p.get_by_label("Password").fill("secret12")
    u.p.get_by_role("button", name="Create account").click()
    expect(u.p.locator(".side .who")).to_contain_text(name)
    u.p.get_by_role("button", name="Sign out").click()
    expect(u.p.get_by_role("heading", name="Sign in")).to_be_visible()


# --------------------------------------------------------------------- chat
@check(user="new", timezone_id="Asia/Kolkata")
def message_date_is_sent_as_typed(u: Ui):
    u.go("/chat")
    u.p.locator("input[type=datetime-local]").fill("2026-03-05T01:30")
    with u.p.expect_request("**/api/chat") as r:
        u.say("I love jazz.")
    ensure(r.value.post_data_json["ts"] == "2026-03-05T01:30:00", f"sent {r.value.post_data_json['ts']}")


@check(user="new")
def failed_message_returns_to_the_box(u: Ui):
    u.go("/chat")
    u.p.route("**/api/chat", lambda r: r.abort())
    u.say("I love jazz.")
    expect(u.p.get_by_role("alert")).to_be_visible()
    expect(u.p.get_by_label("Message", exact=True)).to_have_value("I love jazz.", timeout=2000)
    expect(u.p.locator(".bubble.me")).to_have_count(0)


@check(user="new")
def conversation_survives_page_changes(u: Ui):
    u.go("/chat")
    u.say("I love jazz.")
    expect(u.p.locator(".bubble.bot")).to_contain_text("Noted 1 preference")
    u.p.get_by_role("link", name="Slot timeline").click()
    expect(u.p.get_by_role("heading", name="Slot timeline")).to_be_visible()
    u.p.get_by_role("link", name="Chat", exact=True).click()
    expect(u.p.locator(".bubble.me")).to_have_text("I love jazz.", timeout=2000)


@check(user="new")
def conversation_is_not_shown_to_the_next_user(u: Ui):
    u.go("/chat")
    u.say("I love jazz.")
    expect(u.p.locator(".bubble.bot")).to_contain_text("Noted")
    u.p.get_by_role("button", name="Sign out").click()
    u.p.get_by_role("button", name=re.compile("Continue as")).first.click()
    expect(u.p.get_by_role("heading", name="Chat", exact=True)).to_be_visible()
    expect(u.p.locator(".bubble")).to_have_count(0)


@check(user="new")
def clarification_failure_is_shown_then_answered(u: Ui):
    u.remember("I love sushi.", "I avoid seafood.")
    u.go("/chat")
    ask = u.p.locator(".clarify")
    expect(ask).to_be_visible()
    u.p.route("**/api/clarifications/*", boom)
    ask.get_by_role("button").first.click()
    expect(u.p.get_by_role("alert")).to_contain_text("not saved", timeout=2000)
    u.p.unroute("**/api/clarifications/*")
    ask.get_by_role("button").first.click()
    expect(ask).to_have_count(0)


@check(user="new")
def guided_demo_works_end_to_end(u: Ui):
    u.go("/chat")
    for step, reply in (("1 · Remember", "Noted 1"), ("2 · Revise", "Noted 1"), ("3 · Ask", "ideas")):
        u.p.get_by_role("button", name=re.compile(step)).click()
        u.p.get_by_role("button", name="Send").click()
        expect(u.p.locator(".bubble.bot").last).to_contain_text(reply)
    expect(u.p.get_by_role("heading", name="Recommendation result")).to_be_visible()
    u.p.get_by_role("button", name=re.compile("^Why")).first.click()
    expect(u.p.locator(".proof").first).to_be_visible()


@check(user="new")
def markup_in_messages_stays_text(u: Ui):
    u.go("/chat")
    u.say("I love <img src=x onerror=alert(1)> **jazz**.")
    expect(u.p.locator(".bubble.me")).to_contain_text("<img src=x")
    expect(u.p.locator(".bubble.me img")).to_have_count(0)


# ------------------------------------------------------- layout & navigation
@check(user="demo", viewport=MOBILE)
def every_page_fits_a_phone(u: Ui):
    wide = {}
    for page in ("chat", "memory", "timeline", "scenarios", "compare", "ontology", "evaluation", "data"):
        u.go("/" + page)
        u.p.wait_for_timeout(700)
        narrow = u.p.evaluate("""() => [...document.querySelectorAll('.panel')].filter(e => e.offsetWidth && e.offsetWidth < 280).length""")
        if u.overflow() > 0 or narrow:
            wide[page] = f"overflow {u.overflow()}px, {narrow} squeezed panel(s)"
    ensure(not wide, wide)


@check(user="demo", viewport={"width": 1280, "height": 700})
def sidebar_stays_in_view_on_long_pages(u: Ui):
    u.go("/evaluation")
    u.p.wait_for_selector("text=All systems")
    u.p.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    u.p.wait_for_timeout(200)
    ensure(abs(u.p.locator(".side").bounding_box()["y"]) < 1, f"sidebar at y={u.p.locator('.side').bounding_box()['y']}")


@check(user="new", viewport=MOBILE)
def phone_menu_opens_and_closes(u: Ui):
    u.go("/chat")
    side, menu = u.p.locator(".side"), u.p.get_by_role("button", name="Open navigation")

    def closed():
        u.p.wait_for_function("() => { const e = document.querySelector('.side'); return e.getBoundingClientRect().right <= 0 && getComputedStyle(e).visibility === 'hidden' }", timeout=2000)

    closed()  # and out of reach of the Tab key
    menu.click()
    expect(side).to_be_in_viewport()
    u.p.keyboard.press("Escape")
    closed()
    menu.click()
    u.p.wait_for_timeout(300)
    u.p.mouse.click(350, 400)
    closed()
    menu.click()
    u.p.get_by_role("link", name="Chat", exact=True).click()  # the page already open
    closed()
    menu.click()
    u.p.get_by_role("link", name="Compare").click()
    expect(u.p.get_by_role("heading", name="Compare")).to_be_visible()
    closed()


@check(user="new")
def pages_have_titles_and_start_at_the_top(u: Ui):
    u.go("/scenarios")
    u.p.wait_for_selector("text=Avoids seafood")
    u.p.evaluate("window.scrollTo(0, 600)")
    u.p.get_by_role("link", name="Ontology").click()
    expect(u.p).to_have_title("Ontology · OntoMem", timeout=2000)
    ensure(u.p.evaluate("window.scrollY") == 0, "kept the old scroll position")


@check(user="new")
def tabs_work_with_arrow_keys(u: Ui):
    u.go("/ontology")
    u.p.get_by_role("tab", name="Browse").focus()
    u.p.keyboard.press("ArrowRight")
    expect(u.p.get_by_role("tab", name="Try the mapper")).to_have_attribute("aria-selected", "true", timeout=2000)


@check(user="new")
def page_that_fails_to_download_offers_a_reload(u: Ui):
    u.p.route("**/assets/Compare-*.js", lambda r: r.abort())
    u.go("/chat")
    u.p.get_by_role("link", name="Compare").click()
    expect(u.p.get_by_role("button", name="Reload the page")).to_be_visible(timeout=3000)
    u.p.get_by_role("link", name="Chat", exact=True).click()
    expect(u.p.get_by_role("heading", name="Chat", exact=True)).to_be_visible()


# --------------------------------------------------------- memory & timeline
@check(user="demo")
def memory_graph_is_usable_without_a_mouse(u: Ui):
    u.go("/memory")
    entry = u.p.get_by_role("button", name=re.compile("avoids seafood"))
    entry.focus()
    u.p.keyboard.press("Enter")
    expect(u.p.locator("aside.panel h2")).to_have_text("seafood")
    u.p.get_by_role("button", name=re.compile("All preferences")).click()
    expect(entry).to_be_visible()


@check(user="demo")
def memory_graph_goes_back_in_time(u: Ui):
    u.go("/memory")
    items = u.p.locator(".pref-list li")
    expect(items.first).to_be_visible()
    now = items.count()
    u.p.locator("#asof").fill("300")
    expect(u.p.locator("label[for=asof]")).to_contain_text("As of")
    u.p.wait_for_timeout(600)
    ensure(0 < items.count() < now, f"{items.count()} of {now}")


@check(user="new")
def memory_graph_explains_an_empty_memory(u: Ui):
    u.go("/memory")
    expect(u.p.get_by_text("Nothing remembered yet")).to_be_visible(timeout=3000)


@check(user="new")
def empty_filter_does_not_claim_empty_memory(u: Ui):
    u.remember("I love jazz.")
    u.go("/timeline")
    expect(u.p.locator(".lane")).to_have_count(1)
    u.p.get_by_role("button", name="Changed values").click()
    expect(u.p.get_by_text("Nothing has changed yet")).to_be_visible(timeout=2000)


@check(user="demo")
def timeline_shows_the_statement(u: Ui):
    u.go("/timeline")
    u.p.locator(".seg-v.retired").first.click()
    expect(u.p.locator("aside.panel")).to_contain_text("Until")


# --------------------------------------------- scenarios, compare, ontology
@check(user="new", viewport=MOBILE)
def scenario_result_scrolls_into_view_on_a_phone(u: Ui):
    u.go("/scenarios")
    u.p.get_by_role("button", name=re.compile("^Play")).first.click()
    expect(u.p.get_by_text("Message 1 of")).to_be_in_viewport(timeout=3000)
    u.p.get_by_role("button", name="Next message").click()
    expect(u.p.get_by_text("Message 2 of")).to_be_visible()


@check(user="new")
def compare_gives_each_message_its_own_date(u: Ui):
    u.go("/compare")
    u.p.get_by_label(re.compile("Conversation")).fill("\n".join(f"I love {x}." for x in
        ("jazz", "sushi", "coffee", "tea", "thrillers", "goa", "pizza", "chess", "cheese", "crowds", "japan", "paris")))
    with u.p.expect_request("**/api/compare") as r:
        u.p.get_by_role("button", name="Run both").click()
    ts = [t["ts"] for t in r.value.post_data_json["turns"]]
    ensure(len(set(ts)) == 12 and ts == sorted(ts), ts)
    expect(u.p.get_by_text("OntoMem suggests")).to_be_visible()


@check(user="new")
def compare_needs_a_message(u: Ui):
    u.go("/compare")
    u.p.get_by_label(re.compile("Conversation")).fill("  \n ")
    expect(u.p.get_by_role("button", name="Run both")).to_be_disabled(timeout=2000)


@check(user="new")
def mapper_shows_the_last_phrase_asked(u: Ui):
    u.go("/ontology")
    u.p.get_by_role("tab", name="Try the mapper").click()
    u.p.wait_for_selector("dl.kv")
    held = []
    u.p.route(re.compile(r"/api/ontology/map\?q=suhsi"), held.append)
    u.p.get_by_role("button", name="suhsi").click()
    u.p.wait_for_timeout(150)
    u.p.get_by_role("button", name="learning thai").click()
    expect(u.p.locator("dl.kv")).to_contain_text(re.compile("thai|language", re.I))
    for r in held:
        try:
            r.continue_()  # the older answer arrives last
        except Exception:
            pass
    u.p.wait_for_timeout(400)
    ensure("Sushi" not in u.p.locator("dl.kv").inner_text(), "an older answer replaced the newer one")


@check(user="new")
def ontology_search_unfolds_the_tree(u: Ui):
    u.go("/ontology")
    u.p.get_by_label("Search concepts").fill("zzzz")
    expect(u.p.get_by_text("No concept matches")).to_be_visible(timeout=2000)
    u.p.get_by_label("Search concepts").fill("jazz")
    u.p.locator(".tree ul").first.get_by_role("button", name="jazz", exact=True).click()
    expect(u.p.locator(".tree button.node[aria-current=true]")).to_have_text("jazz", timeout=2000)


@check(user="demo")
def review_queue_failure_is_not_an_empty_queue(u: Ui):
    u.p.route("**/api/ontology/proposals*", boom)
    u.go("/ontology")
    u.p.get_by_role("tab", name="Review queue").click()
    expect(u.p.get_by_role("alert")).to_be_visible(timeout=3000)
    expect(u.p.get_by_text("Nothing to review")).to_have_count(0)


# --------------------------------------------------------------- evaluation
@check(user="new")
def every_failure_filter_has_a_matching_system(u: Ui):
    # judged by the responses: rows of the previous choice stay on screen while the next one loads
    rows: dict[str, int] = {}
    u.p.on("response", lambda r: rows.update({r.url: len(r.json())}) if "/api/eval/failures" in r.url else None)
    u.go("/evaluation")
    u.p.get_by_role("tab", name="Failure browser").click()
    choices = 0
    for exp in ("Gold extraction", "End-to-end", "Noisy extraction"):
        u.p.get_by_label("Experiment").select_option(label=exp)
        for opt in u.p.get_by_label("System").locator("option").all_inner_texts():
            u.p.get_by_label("System").select_option(label=opt)
            u.p.wait_for_timeout(250)
            choices += 1
    empty = [url.split("?")[1] for url, n in rows.items() if not n]
    ensure(not empty, f"always empty: {empty}")
    ensure(len(rows) == choices, f"{len(rows)} requests for {choices} choices")


@check(user="new")
def running_experiment_survives_a_tab_change(u: Ui):
    u.go("/evaluation")
    u.p.get_by_role("tab", name="Run an experiment").click()
    u.p.get_by_label("Users").fill("")
    expect(u.p.get_by_role("button", name="Start run")).to_be_disabled(timeout=2000)
    u.p.get_by_label("Users").fill("3")
    u.p.get_by_role("button", name="Start run").click()
    expect(u.p.get_by_text(re.compile("^run-"))).to_be_visible()
    u.p.get_by_role("tab", name="Ablation").click()
    u.p.get_by_role("tab", name="Run an experiment").click()
    expect(u.p.get_by_text(re.compile("^run-"))).to_be_visible(timeout=3000)
    expect(u.p.locator("table.t")).to_be_visible(timeout=60000)


@check(user="new")
def every_evaluation_tab_renders(u: Ui):
    u.go("/evaluation")
    for tab, sign in (("Ablation", "Switching off one part"), ("p/q model", "stale memory"), ("Ontology growth", "Review log"),
                      ("Report figures", "SVG"), ("Main results", "What this shows")):
        u.p.get_by_role("tab", name=tab).click()
        expect(u.p.get_by_text(sign).first).to_be_visible()


# ----------------------------------------------------------- data & privacy
@check(user="new")
def query_results_keep_the_users_words(u: Ui):
    u.remember("I love jazz w/ friends.")
    u.go("/data")
    u.p.get_by_label("SPARQL query").fill("PREFIX pref: <https://w3id.org/ontomem/pref#> SELECT ?t ?c WHERE { ?p pref:sourceText ?t ; pref:concept ?c }")
    u.p.get_by_role("button", name="Run query").click()
    expect(u.p.locator("table.t tbody")).to_contain_text("I love jazz w/ friends.", timeout=3000)
    expect(u.p.locator("table.t tbody")).not_to_contain_text("https://")


@check(user="new")
def construct_queries_show_their_triples(u: Ui):
    u.remember("I love jazz.")
    u.go("/data")
    u.p.get_by_label("SPARQL query").fill("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o } LIMIT 5")
    u.p.get_by_role("button", name="Run query").click()
    expect(u.p.locator("table.t tbody tr")).to_have_count(5, timeout=3000)


@check(user="new")
def failed_download_validation_and_deletion_say_so(u: Ui):
    u.go("/data")
    for url, name in (("**/api/me/export*", "Download Turtle"), ("**/api/validate/graph", "Validate my memory"), ("**/api/me/data", "Delete my memory")):
        u.p.route(url, boom)
        if name.startswith("Delete"):
            u.p.get_by_label("Type your username to confirm").fill(u.username)
        u.p.get_by_role("button", name=name).click()
        expect(u.p.locator("section", has=u.p.get_by_role("button", name=name)).get_by_role("alert")).to_be_visible(timeout=2000)


@check(user="new")
def deleting_the_memory_clears_what_is_on_screen(u: Ui):
    u.go("/chat")
    u.say("I love jazz.")
    expect(u.p.locator(".bubble.bot")).to_contain_text("Noted")
    u.p.get_by_role("link", name="Data & privacy").click()
    u.p.get_by_role("button", name="Run query").click()
    expect(u.p.locator("table.t")).to_contain_text("jazz")
    with u.p.expect_download() as d:
        u.p.get_by_role("button", name="Download JSON-LD").click()
    ensure("jazz" in open(d.value.path(), encoding="utf8").read(), "download has no data")
    u.p.get_by_label("Type your username to confirm").fill(u.username)
    u.p.get_by_role("button", name="Delete my memory").click()
    expect(u.p.get_by_text(re.compile("^Deleted 1 event"))).to_be_visible()
    expect(u.p.locator("table.t")).to_have_count(0, timeout=2000)
    u.p.get_by_role("link", name="Chat", exact=True).click()
    expect(u.p.locator(".bubble")).to_have_count(0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    failed = 0
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for fn, opts in CHECKS:
            if a.only not in fn.__name__:
                continue
            opts = dict(opts)
            user = opts.pop("user")
            ctx = b.new_context(**{"viewport": {"width": 1440, "height": 900}, "reduced_motion": "reduce", **opts})
            ctx.set_default_timeout(8000)
            u = Ui(ctx.new_page(), a.base)
            try:
                u.sign_in(user)
                fn(u)
                ensure(not u.problems, f"uncaught errors: {u.problems}")
                print("ok   ", fn.__name__)
            except Exception as e:
                failed += 1
                print("FAIL ", fn.__name__, "-", " ".join(str(e).split())[:200])
            ctx.close()
        b.close()
    print(f"\n{failed} failed")
    return failed


if __name__ == "__main__":
    sys.exit(main())
