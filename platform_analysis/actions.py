# -*- encoding: utf-8 -*-
#
# Social Network Analysis of lists of actions: who or what did what, on what
# and when
#
# Author: Massimo Menichinelli
# Homepage: http://www.openp2pdesign.org
# License: LGPL-3.0-only
#

import datetime
import json
import warnings


FORMAT = "openmeta-actions"
VERSIONS = ["0.1"]
VERBS = ["created", "edited", "moved", "deleted", "commented", "invited",
         "removed"]


def read_openmeta_actions(filename):
    """
    Read a file with the actions of a project, in the format openmeta-actions
    of OpenMetaPlatform, with usernames or with codes.

    Returns the content of the file as a dict, with real dates in the actions.
    A file that cannot be read safely gives a ValueError that says why.
    """

    with open(filename, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except ValueError as error:
            raise ValueError(
                "%s is not a JSON file: %s" % (filename, error)) from error

    found = data.get("format") if isinstance(data, dict) else None
    if found != FORMAT:
        raise ValueError("%s: the format should be %s, but it is %r" % (
            filename, FORMAT, found))
    if data.get("formatVersion") not in VERSIONS:
        raise ValueError(
            "%s: this version of platform_analysis reads version %s of the "
            "format, but the file has version %r" % (
                filename, " or ".join(VERSIONS), data.get("formatVersion")))
    if not isinstance(data.get("actions"), list):
        raise ValueError("%s has no list of actions" % filename)

    ids = set()
    unknown = 0
    for number, action in enumerate(data["actions"], start=1):
        where = "%s, action %d" % (filename, number)
        if not isinstance(action, dict) or not isinstance(
                action.get("id"), str):
            raise ValueError("%s has no id" % where)
        where += " (%s)" % action["id"]
        if action["id"] in ids:
            raise ValueError("%s: another action has the same id" % where)
        ids.add(action["id"])
        check_action(action, where)
        if None in [action["actor"]["id"], action["object"]["id"],
                    *action["mentions"]]:
            unknown += 1

    if unknown > 0:
        warnings.warn(
            "%s: %d action%s with a person that the platform does not know. "
            "The networks leave these people out." % (
                filename, unknown, "" if unknown == 1 else "s"), stacklevel=2)

    return data


def check_action(action, where):
    """
    Check one action, and change its date from text to a date.
    """

    try:
        date = datetime.datetime.fromisoformat(action.get("date"))
    except (TypeError, ValueError):
        raise ValueError("%s: the date %r cannot be read" % (
            where, action.get("date"))) from None
    if date.tzinfo is None:
        date = date.replace(tzinfo=datetime.timezone.utc)
    action["date"] = date

    if action.get("verb") not in VERBS:
        raise ValueError("%s: the verb %r is not one of %s" % (
            where, action.get("verb"), ", ".join(VERBS)))

    check_thing(action.get("actor"), "actor", where)
    if action["actor"]["kind"] not in ("person", "system"):
        raise ValueError("%s: the actor is a %r, not a person or system" % (
            where, action["actor"]["kind"]))

    check_thing(action.get("object"), "object", where)
    if action.get("about") is not None:
        check_thing(action["about"], "about", where)
    for key in ("object", "about"):
        # It would have the same id as the non-human that acts
        if (action.get(key) or {}).get("kind") == "system":
            raise ValueError("%s: the kind of %s cannot be system" % (
                where, key))

    action["mentions"] = action.get("mentions") or []
    if not isinstance(action["mentions"], list):
        raise ValueError("%s: mentions is not a list" % where)


def check_thing(thing, key, where):
    """
    Check who or what is in an action: a kind and an id. Only the id of a
    person can be None, when the platform does not know who it was.
    """

    if not isinstance(thing, dict) or not isinstance(thing.get("kind"), str):
        raise ValueError("%s: %s needs a kind and an id, but it is %r" % (
            where, key, thing))
    # The character between kind and id in the names of the nodes
    if ":" in thing["kind"]:
        raise ValueError("%s: the kind of %s cannot have a colon: %r" % (
            where, key, thing["kind"]))
    if not isinstance(thing.setdefault("id", None), str) and not (
            thing["kind"] == "person" and thing["id"] is None):
        raise ValueError("%s: %s has no id" % (where, key))
