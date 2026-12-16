#!/usr/bin/env python3
"""Check member sites and open or update one issue for dead links."""

import argparse
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request

from build import SiteError, load_sites

USER_AGENT = "webring-link-check/1.0"
ISSUE_MARKER = "<!-- webring-link-check -->"
ISSUE_TITLE = "Dead links in the webring"


def check_url(url, timeout, attempts):
    last_error = None
    for attempt in range(attempts):
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT}, method="GET"
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                response.read(1024)
                if response.status < 400:
                    return None
                last_error = "HTTP %d" % response.status
        except urllib.error.HTTPError as error:
            last_error = "HTTP %d" % error.code
        except Exception as error:
            last_error = str(error) or error.__class__.__name__
        if attempt + 1 < attempts:
            time.sleep(2)
    return last_error or "unknown error"


def github_api(method, path, token, payload=None):
    url = "https://api.github.com" + path
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
    return json.loads(body.decode("utf-8")) if body else None


def find_marker_issues(repo, token):
    issues = github_api("GET", "/repos/%s/issues?state=open&per_page=100" % repo, token)
    return [
        issue
        for issue in issues
        if "pull_request" not in issue
        and (
            issue.get("title") == ISSUE_TITLE
            or ISSUE_MARKER in (issue.get("body") or "")
        )
    ]


def report_dead_links(dead, token, repo):
    body = (
        "%s\n\nThe scheduled link check found these member sites failing:\n\n%s\n\nChecked at %s."
        % (
            ISSUE_MARKER,
            "\n".join(
                "- `%s` (%s): <%s> — %s"
                % (site["slug"], site["title"], site["url"], error)
                for site, error in dead
            ),
            datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        )
    )
    existing = find_marker_issues(repo, token)
    if existing:
        issue = github_api(
            "PATCH",
            "/repos/%s/issues/%d" % (repo, existing[0]["number"]),
            token,
            {"title": ISSUE_TITLE, "body": body},
        )
        print("Updated issue %s" % issue["html_url"])
    else:
        issue = github_api(
            "POST",
            "/repos/%s/issues" % repo,
            token,
            {"title": ISSUE_TITLE, "body": body},
        )
        print("Opened issue %s" % issue["html_url"])


def close_dead_link_issues(token, repo):
    existing = find_marker_issues(repo, token)
    for issue in existing:
        github_api(
            "PATCH",
            "/repos/%s/issues/%d" % (repo, issue["number"]),
            token,
            {"state": "closed"},
        )
        print("Closed issue %s" % issue["html_url"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        sites = load_sites()
    except SiteError as error:
        for line in str(error).splitlines():
            print("error: %s" % line, file=sys.stderr)
        return 1

    dead = []
    for site in sites:
        error = check_url(site["url"], args.timeout, args.attempts)
        if error is None:
            print("ok: %s" % site["slug"])
        else:
            print("dead: %s (%s)" % (site["slug"], error))
            dead.append((site, error))

    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if token and repo:
        if dead:
            report_dead_links(dead, token, repo)
        else:
            close_dead_link_issues(token, repo)
        return 0
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())
