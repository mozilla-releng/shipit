from pprint import pprint

import pytest
from flask import Flask

from shipit_api.admin import github


@pytest.fixture(autouse=True)
def setup(monkeypatch, mocker):
    app = Flask(__name__)
    app.config["GITHUB_TOKEN"] = "token"
    with app.app_context():
        monkeypatch.setattr(github, "current_app", app)
        mocker.patch("shipit_api.admin.github._require_auth", return_value=None)
        yield


def test_list_github_branches(responses):
    rsp1 = responses.post(
        "https://api.github.com/graphql",
        json={
            "data": {
                "repository": {
                    "refs": {
                        "nodes": [
                            {
                                "name": "foo",
                                "target": {"committedDate": "1", "oid": "r1", "messageHeadline": "msg foo", "author": {"name": "A", "email": "a@x"}},
                            },
                            {
                                "name": "bar",
                                "target": {"committedDate": "2", "oid": "r2", "messageHeadline": "msg bar", "author": {"name": "A", "email": "a@x"}},
                            },
                        ],
                        "pageInfo": {"hasNextPage": True, "endCursor": "abc"},
                    }
                }
            }
        },
    )
    rsp2 = responses.post(
        "https://api.github.com/graphql",
        json={
            "data": {
                "repository": {
                    "refs": {
                        "nodes": [
                            {
                                "name": "baz",
                                "target": {"committedDate": "3", "oid": "r3", "messageHeadline": "msg baz", "author": {"name": "A", "email": "a@x"}},
                            }
                        ],
                        "pageInfo": {"hasNextPage": False, "endCursor": "def"},
                    }
                }
            }
        },
    )
    repos = github.list_github_branches("org", "repo", limit=2)
    assert b"after" not in rsp1.calls[0].request.body
    assert b'after: \\"abc\\",' in rsp2.calls[0].request.body

    print("Dumping for copy/paste:")
    pprint(repos)
    assert repos == [
        {"author": "A <a@x>", "committer_date": "1", "message": "msg foo", "name": "foo", "revision": "r1"},
        {"author": "A <a@x>", "committer_date": "2", "message": "msg bar", "name": "bar", "revision": "r2"},
        {"author": "A <a@x>", "committer_date": "3", "message": "msg baz", "name": "baz", "revision": "r3"},
    ]


def test_get_file_from_github(responses):
    text = "foo"

    responses.post(
        "https://api.github.com/graphql",
        json={"data": {"repository": {"object": {"text": text}}}},
    )
    assert github.get_file_from_github("org", "repo", "abc", "version.txt") == text

    with pytest.raises(ValueError):
        github.get_file_from_github("org", "repo", "abc", "package.json")

    assert github.get_file_from_github("mozilla-extensions", "repo", "abc", "package.json") == text
