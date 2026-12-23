# -*- coding: utf-8 -*-
"""Regression tests for gtm-tag-audit, run on the anonymised example containers.

    python -m unittest discover -s tests/gtm-tag-audit
"""
import copy
import json
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "gtm-tag-audit")
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLES = os.path.join(ROOT, "references", "examples")
sys.path.insert(0, SCRIPTS)

import build_audit_xlsx  # noqa: E402
import openpyxl  # noqa: E402


def extract(path):
    """Runs extract_container.py and returns (process, view or None)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "view.json")
        proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "extract_container.py"), path, "--table",
                               "--out", out], capture_output=True, text=True)
        view = json.loads(read(out)) if os.path.exists(out) else None
    return proc, view


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def example(name):
    return os.path.join(EXAMPLES, name)


def write(tmp, name, text):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class Extraction(unittest.TestCase):
    def test_every_example_is_recognised(self):
        expected = {"gtm_client_code_example.js": ("GTM", "client code", 8),
                    "gtm_interface_export_example.json": ("GTM", "interface export", 8),
                    "mtm_client_code_example.js": ("MTM", "client code", 5),
                    "mtm_interface_export_example.json": ("MTM", "interface export", 6),
                    "tagcommander_client_code_example.js": ("Tag Commander", "client code", 13)}
        for name, (platform, source, count) in expected.items():
            proc, view = extract(example(name))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual((view["platform"], view["source"], len(view["tags"])), (platform, source, count), name)

    def test_gtm_client_and_export_agree(self):
        _, client = extract(example("gtm_client_code_example.js"))
        _, export = extract(example("gtm_interface_export_example.json"))
        self.assertEqual({t["id"] for t in client["tags"]}, {t["id"] for t in export["tags"]})
        blocked = lambda v: {t["id"] for t in v["tags"] if t["blocking"]}
        self.assertEqual(blocked(client), blocked(export))

    def test_secrets_masked_in_view_and_raw_unless_kept(self):
        d = json.loads(read(example("gtm_interface_export_example.json")))
        cv = d.get("containerVersion", d)
        token, key, phrase = "EAAB" + "x7Kq2" * 8, "sk_test_" + "9fQ" * 6, "a sentence with a token word"
        cv["variable"].append({"variableId": "990", "name": "Const - Meta API Token", "type": "c",
                               "parameter": [{"type": "TEMPLATE", "key": "value", "value": token}]})
        cv["variable"].append({"variableId": "991", "name": "Const - Page language", "type": "c",
                               "parameter": [{"type": "TEMPLATE", "key": "value", "value": "fr-FR-long-enough"}]})
        cv["tag"][0].setdefault("parameter", []).extend([
            {"type": "TEMPLATE", "key": "apiKey", "value": key},
            {"type": "TEMPLATE", "key": "tokenLabel", "value": phrase}])
        with tempfile.TemporaryDirectory() as tmp:
            src = write(tmp, "export.json", json.dumps(d))
            out, raw = os.path.join(tmp, "v.json"), os.path.join(tmp, "r.json")
            proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "extract_container.py"), src,
                                   "--out", out, "--raw", raw], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for path in (out, raw):
                text = read(path)
                self.assertNotIn(token, text, path)
                self.assertNotIn(key, text, path)
                self.assertIn("[secret masked: %d chars]" % len(token), text, path)
                self.assertIn("fr-FR-long-enough", text, path)   # not secret by its name
                self.assertIn(phrase, text, path)                # a sentence is not a secret
            self.assertIn("2 secret value(s)", proc.stdout)
            self.assertIn("Const - Meta API Token", proc.stdout)
            self.assertNotIn(token, proc.stdout)
            kept = subprocess.run([sys.executable, os.path.join(SCRIPTS, "extract_container.py"), src,
                                   "--out", out, "--keep-secrets"], capture_output=True, text=True)
            self.assertIn(token, read(out))
            self.assertIn("kept in clear", kept.stdout)

    def test_server_export_clients_and_transformations(self):
        """Clients and transformations of a server container, and the tags each transformation touches."""
        P = lambda k, v, typ="TEMPLATE": {"type": typ, "key": k, "value": v}
        rows = lambda key, vals: {"type": "LIST", "key": key, "list": [
            {"type": "MAP", "map": [P(key2, v) for key2, v in (pair if isinstance(pair, list) else [pair])]}
            for pair in vals]}
        ed = lambda vid, name, path: {"variableId": vid, "name": name, "type": "ed",
                                      "parameter": [P("keyPath", path)]}
        tag = lambda tid, name, typ, params=(): {"tagId": tid, "name": name, "type": typ, "parameter": list(params),
                                                  "firingTriggerId": ["10"]}
        def tf(tid, name, typ, params, all_except, tags=(), types=()):
            return {"transformationId": tid, "name": name, "type": typ, "parameter": params + [
                P("matchingConditionsEnabled", "false", "BOOLEAN"), P("allTagsExcept", all_except, "BOOLEAN"),
                {"type": "TEMPLATE", "key": "booleanExpressionString"},
                {"type": "LIST", "key": "affectedTags", "list": [
                    {"type": "MAP", "map": [{"type": "TAG_REFERENCE", "key": "tagReference", "value": n}]} for n in tags]},
                {"type": "LIST", "key": "affectedTagTypes", "list": [
                    {"type": "MAP", "map": [P("tagType", ty), {"type": "LIST", "key": "tagTypeExceptions", "list": [
                        {"type": "MAP", "map": [{"type": "TAG_REFERENCE", "key": "tagReference", "value": n}]}
                        for n in exc]}]} for ty, exc in types]}]}
        cv = {"container": {"publicId": "GTM-XXXXXXX", "usageContext": ["SERVER"]},
              "client": [{"clientId": "1", "name": "GA4", "type": "gaaw_client", "parameter": [
                  P("activateDefaultPaths", "true", "BOOLEAN"), P("cookieManagement", "server"),
                  P("cookieName", "FPID"), P("cookieDomain", "auto"), P("cookieMaxAgeInSec", "63072000")]}],
              "variable": [ed("1", "email", "user_data.email"), ed("2", "update list", "consent_update"),
                           {"variableId": "3", "name": "hash email", "type": "cvt_1",
                            "parameter": [P("input", "{{email}}")]}],
              "trigger": [{"triggerId": "10", "name": "page view", "type": "ALWAYS"},
                          {"triggerId": "11", "name": "vendor refused", "type": "ALWAYS", "filter": [
                              {"type": "CONTAINS", "parameter": [P("arg0", "{{update list}}"), P("arg1", "vendor")]}]}],
              "tag": [tag("1", "Ads conversion", "sgtmadsct"), tag("2", "Ads conversion 2", "sgtmadsct"),
                      tag("3", "Vendor CAPI", "cvt_9", [P("email", "{{hash email}}")]),
                      tag("4", "Meta CAPI", "cvt_8")],
              "transformation": [
                  tf("50", "user_data except Ads", "tf_exclude_params", [rows("excludedParamsTable", [("excludedParams", "user_data")])],
                     "true", types=[("sgtmadsct", ["Ads conversion 2"])]),
                  tf("51", "_fbc for Meta only", "tf_exclude_params", [rows("excludedParamsTable", [("excludedParams", "_fbc")])],
                     "true", tags=["Meta CAPI"]),
                  tf("52", "consent lists", "tf_exclude_params", [rows("excludedParamsTable", [("excludedParams", "consent_update")])],
                     "true"),
                  tf("53", "page path for Ads", "tf_augment_event",
                     [rows("augmentEventTable", [[("paramName", "page_location"), ("paramValue", "{{Page Path}}")]])],
                     "false", tags=["Ads conversion", "Deleted tag"])]}
        with tempfile.TemporaryDirectory() as tmp:
            src = write(tmp, "server.json", json.dumps({"exportFormatVersion": 2, "containerVersion": cv}))
            proc, view = extract(src)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(view["meta"]["usage_context"], ["SERVER"])
        client = view["clients"][0]
        self.assertIn("cookie FPID managed by the server", client["summary"])
        self.assertIn("730 days", client["summary"])
        tfs = {x["id"]: x for x in view["transformations"]}
        # all tags except type sgtmadsct, but the exception within that type is touched
        self.assertEqual(tfs["50"]["touches_tags"], ["2", "3", "4"])
        self.assertEqual(tfs["51"]["touches_tags"], ["1", "2", "3"])
        self.assertEqual(tfs["52"]["touches_tags"], ["1", "2", "3", "4"])
        self.assertEqual(tfs["53"]["touches_tags"], ["1"])
        self.assertEqual(tfs["53"]["affected_tags_mode"], "only the listed tags")
        self.assertEqual(tfs["53"]["listed_tags_not_found"], ["Deleted tag"])
        tags = {t["id"]: t for t in view["tags"]}
        self.assertTrue(any(x.startswith("50 Exclude parameters: removes user_data") for x in tags["3"]["transformations"]))
        self.assertFalse(any(x.startswith("50 ") for x in tags["1"].get("transformations", [])))
        # a tag that reads, through a chain of variables, event data removed for it; a trigger that reads a removed key
        self.assertTrue(any("tag(s) 3 read event data 'user_data.email'" in c and "transformation 50" in c
                            for c in view["checks"]), view["checks"])
        self.assertTrue(any("transformation 52" in c and "vendor refused#11" in c for c in view["checks"]), view["checks"])
        self.assertIn("Client   : GA4#1", proc.stdout)
        self.assertIn("Transfo. : _fbc for Meta only#51", proc.stdout)
        self.assertIn("Deleted tag", proc.stdout)

    def test_template_api_versions_and_source_fingerprint(self):
        """API versions written in templates (piste G14): LinkedIn header, Meta version constant, version taken from a tag
        field, comments ignored; a Check for a LinkedIn version a year older than the export, used by an active tag;
        the source file's sha256 in meta (R18)."""
        import hashlib
        src = Path(__file__).parent / "scenarios" / "server-transformations" / "input" / "export.json"
        d = json.loads(src.read_text(encoding="utf-8"))
        d["exportTime"] = "2026-12-18 10:00:00"
        cv = d["containerVersion"]
        cid = str(cv.get("containerId", ""))
        js = "___SANDBOXED_JS_FOR_SERVER___\nconst sendHttpRequest = require('sendHttpRequest');\n"
        cv["customTemplate"] += [
            {"templateId": "LI1", "name": "LinkedIn CAPI (example)", "templateData": js +
             "// see https://graph.facebook.com/v1.0/ in another template\n"
             "sendHttpRequest('https://api.linkedin.com/rest/conversionEvents', {headers: {'LinkedIn-Version': '202407'}});"},
            {"templateId": "LI2", "name": "LinkedIn CAPI (field)", "templateData": js +
             "sendHttpRequest('https://api.linkedin.com/rest/conversionEvents', {headers: {'Linkedin-Version': data.apiVersion}});"},
            {"templateId": "FB1", "name": "Meta CAPI (example)", "templateData": js +
             "const API_VERSION = 'v21.0';\nsendHttpRequest('https://graph.facebook.com/' + API_VERSION + '/1/events');"}]
        cv["tag"] += [{"tagId": "40", "name": "LinkedIn - Lead", "type": "cvt_%s_LI1" % cid, "parameter": [], "firingTriggerId": ["2147479574"]},
                      {"tagId": "41", "name": "LinkedIn - Lead (field)", "type": "cvt_%s_LI2" % cid,
                       "parameter": [{"type": "TEMPLATE", "key": "apiVersion", "value": "202601"}], "firingTriggerId": ["2147479574"]}]
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "server.json", json.dumps(d))
            proc, view = extract(path)
            sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(view["meta"]["source_sha256"], sha)
        self.assertEqual(view["meta"]["source_file"], "server.json")
        tpl = {t["name"]: t for t in view["meta"]["custom_templates"]}
        self.assertEqual([(x["vendor"], x["version"], x["where"]) for x in tpl["LinkedIn CAPI (example)"]["api_versions"]],
                         [("LinkedIn", "202407", "header LinkedIn-Version")])  # the Graph API address in a comment is ignored
        self.assertEqual(tpl["Meta CAPI (example)"]["api_versions"][0]["version"], "v21.0")
        self.assertEqual(tpl["Meta CAPI (example)"]["used_by"], [])
        tags = {t["id"]: t for t in view["tags"]}
        self.assertEqual(tags["41"]["api_versions"][0]["version"], "202601")  # read in the tag's field
        self.assertEqual(tags["41"]["api_versions"][0]["field"], "apiVersion")
        note = next(n for n in view["notes"] if n.startswith("API versions written in templates"))
        self.assertIn("Meta CAPI (example): Meta constant API_VERSION v21.0 (used by no tag)", note)
        li = [c for c in view["checks"] if c.startswith("LinkedIn-Version")]
        self.assertEqual(len(li), 1, view["checks"])  # 202601 is 11 months old: no Check
        self.assertIn("LinkedIn-Version 202407 in template LinkedIn CAPI (example), used by active tag(s) 40: 29 months before 2026-12-18", li[0])
        self.assertIn("API versions", proc.stdout)

    def test_server_container_reading(self):
        """A server export: built-in and custom triggers named, what each template sends (hosts and cookies from its
        permissions, IP and user agent from its code), consent read in event data, unused elements, no Gtag line."""
        src = Path(__file__).parent / "scenarios" / "server-transformations" / "input" / "export.json"
        d = json.loads(src.read_text(encoding="utf-8"))
        cv = d["containerVersion"]
        tpl = next(c for c in cv["customTemplate"] if c["templateId"] == "CAPI1")
        tpl["templateData"] = tpl["templateData"].replace(
            "const sendHttpRequest", "// docs: https://docs.example.org/guide\nconst setCookie = require('setCookie');\n"
            "const sendHttpRequest").split("___SERVER_PERMISSIONS___")[0] + (
            '___SERVER_PERMISSIONS___\n[{"instance": {"key": {"publicId": "set_cookies"}, "param": '
            '[{"key": "allowedCookies", "value": {"type": 2, "listItem": [{"type": 3, "mapKey": [{"type": 1, "string": "name"}], '
            '"mapValue": [{"type": 1, "string": "vendor_click_id"}]}]}}]}}]')
        cv["tag"].append({"tagId": "35", "name": "Linker", "type": "sgtmadscl", "parameter": [], "firingTriggerId": ["2147479574"]})
        cv["trigger"].append({"triggerId": "14", "name": "unused trigger", "type": "ALWAYS"})
        cv["variable"].append({"variableId": "25", "name": "Const - unused", "type": "c", "parameter": []})
        cv["customTemplate"].append({"templateId": "OLD9", "name": "Old template",
                                     "templateData": "___SANDBOXED_JS_FOR_SERVER___\ndata.gtmOnSuccess();"})
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "server.json", json.dumps(d)))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tags = {t["id"]: t for t in view["tags"]}
        self.assertEqual(tags["35"]["firing"][0]["name"], "All Pages")
        self.assertIn("built-in, server", tags["35"]["firing"][0]["type"])
        self.assertIn("custom (server", tags["32"]["firing"][0]["type"])
        ss = " | ".join(tags["32"]["signals"]["server_side"])
        self.assertIn("sends server to server (sendHttpRequest) to api.vendor-example.com", ss)
        self.assertNotIn("docs.example.org", ss)  # an address in a comment is not where the tag sends
        self.assertIn("setCookie): vendor_click_id", ss)
        self.assertTrue(any("ip_override" in x and "user_agent" in x for x in tags["32"]["signals"]["user_data"]))
        self.assertTrue(any("consent read in the event data (consent_vendors) by its blocking trigger" in x
                            for x in tags["33"]["signals"]["consent_api"]))
        self.assertIn("Conversion Linker (server)", " ".join(tags["35"]["signals"]["server_side"]))
        unused = [c for c in view["checks"] if c.startswith("unused elements")]
        self.assertEqual(len(unused), 1, view["checks"])
        for x in ("unused trigger#14", "Const - unused", "Old template"):
            self.assertIn(x, unused[0])
        self.assertNotIn("SHA-256 hash", unused[0])  # a template used by a variable is used
        self.assertIn("Gtag set.: not applicable (server container", proc.stdout)

    def test_export_view_says_what_variables_read(self):
        _, export = extract(example("gtm_interface_export_example.json"))
        cookie = [v for v in export["variables"] if v["name"] == "Cookie CMP"][0]
        self.assertEqual(cookie["params"]["name"], "cmp_consent")
        _, mtm = extract(example("mtm_interface_export_example.json"))
        self.assertTrue(mtm["variables"])

    def test_gtm_export_keeps_consent_types_and_sequencing(self):
        d = json.loads(read(example("gtm_interface_export_example.json")))
        tag = d["containerVersion"]["tag"][1]
        tag["consentSettings"] = {"consentStatus": "NEEDED", "consentType": {
            "type": "LIST", "list": [{"type": "TEMPLATE", "value": "ad_storage"}]}}
        tag["setupTag"] = [{"tagName": "CMP - Consent initialization"}]
        with tempfile.TemporaryDirectory() as tmp:
            _, view = extract(write(tmp, "export.json", json.dumps(d)))
        row = view["tags"][1]
        self.assertEqual((row["consent_native"], row["consent_types"]), ("NEEDED", ["ad_storage"]))
        self.assertEqual(row["setup_tags"], ["CMP - Consent initialization"])

    def test_gtm_client_resolves_tables_consent_and_sequencing(self):
        js = '''var data = {"resource": {"version":"3","macros":[{"function":"__k","vtp_name":"cmp"},
{"function":"__remm","vtp_input":["macro",0],"vtp_map":["list",["map","key","ads=1","value","granted"]],
 "vtp_defaultValue":"denied"},{"function":"__j","vtp_name":"window.user.email"},{"function":"__e"}],
"tags":[{"function":"__awct","tag_id":5,"vtp_email":["macro",2],"consent":["list","ad_storage","ad_user_data"],
 "setup_tags":["list",["tag",1,0]],"priority":10},{"function":"__html","tag_id":6,"vtp_html":"x"}],
"predicates":[{"function":"_eq","arg0":["macro",1],"arg1":"granted"},{"function":"_eq","arg0":["macro",3],"arg1":"gtm.js"}],
"rules":[[["if",0,1],["add",0]]]},"runtime":[]};'''
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tag = view["tags"][0]
        condition = tag["firing"][0]["if"][0]
        self.assertIn("cookie:cmp", condition)      # the table's input is resolved
        self.assertIn("ads=1=>granted", condition)  # and its rows
        self.assertEqual(tag["params"]["email"], "{{JS variable:window.user.email}}")
        self.assertEqual(tag["consent_native"], ["ad_storage", "ad_user_data"])
        self.assertEqual((tag["setup_tags"], tag["priority"]), (["6"], 10))

    def test_tag_commander_handler_with_nested_callback(self):
        text = read(example("tagcommander_client_code_example.js"))
        patched = re.sub(r"(tC\.event\.purchaseListFunctions\.push\(\(function\(t,e\)\{)",
                         r'\1tC.onDomReady((function(){tC.log("x")})),', text, count=1)
        self.assertNotEqual(text, patched)
        with tempfile.TemporaryDirectory() as tmp:
            _, view = extract(write(tmp, "tc.js", patched))
        tag = [t for t in view["tags"] if t["id"] == "132"][0]
        self.assertEqual((tag["status"], len(tag["launches"])), ("active", 1))
        orphan = [t for t in view["tags"] if t["id"] == "140"][0]
        self.assertEqual(orphan["launches"], [])

    def test_tag_commander_name_in_single_quotes(self):
        # terser writes the name in single quotes when it contains a double quote
        text = read(example("tagcommander_client_code_example.js"))
        old = 'tC.launchTag(132,"Meta - Purchase",2652,1234,5,11)'
        self.assertIn(old, text)
        patched = text.replace(old, "tC.launchTag(132,'Meta - \"Purchase\" d\\'achat',2652,1234,5,11)")
        with tempfile.TemporaryDirectory() as tmp:
            _, view = extract(write(tmp, "tc.js", patched))
        tag = [t for t in view["tags"] if t["id"] == "132"][0]
        self.assertEqual((tag["status"], tag["name"]), ("active", 'Meta - "Purchase" d\'achat'))

    def test_tag_commander_wrongly_encoded_scope_value_is_flagged(self):
        text = read(example("tagcommander_client_code_example.js"))
        self.assertIn('"trial"', text)
        patched = text.replace('"trial"', '"pr\u00c3\u00a9contractuel"')
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "tc.js", patched))
        launch = [t for t in view["tags"] if t["id"] == "122"][0]["launches"][0]
        self.assertIn("pr\u00e9contractuel", launch["scope"])
        self.assertTrue(launch["scope_encoding_suspect"])
        self.assertIn("wrongly encoded", proc.stdout)

    def test_server_side_map_is_the_same_from_client_code_and_export(self):
        for name in ("gtm_client_code_example.js", "gtm_interface_export_example.json"):
            proc, view = extract(example(name))
            self.assertEqual(len(view["server_side"]), 1, name)
            entry = view["server_side"][0]
            self.assertEqual((entry["endpoint"], entry["declared_by"]), ("https://sgtm.example-shop.com", ["20"]))
            self.assertEqual([h["tag_id"] for h in entry["hits"]], ["20", "21"])
            self.assertEqual(entry["hits"][1]["event"], "purchase")
            self.assertEqual(list(entry["hits"][1]["parameters"]), ["value"])
            routed = {t["id"] for t in view["tags"] if (t.get("signals") or {}).get("server_side")}
            self.assertEqual(routed, {"20", "21"}, name)
            self.assertIn("Endpoint : https://sgtm.example-shop.com", proc.stdout)

    def test_runtime_keywords_are_not_signals(self):
        # the tool's own library contains every keyword: only the tags' text counts
        js = '''var data = {"resource": {"version":"1","macros":[{"function":"__e"}],
"tags":[{"function":"__googtag","tag_id":1,"vtp_tagId":"G-AAAA"}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.js"}],"rules":[[["if",0],["add",0]]]},
"runtime":[["server_container_url","transport_url","user_data","fbq('consent','grant')"]]};'''
        with tempfile.TemporaryDirectory() as tmp:
            _, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(view["server_side"], [])
        self.assertFalse(view["tags"][0].get("signals"))

    def test_user_data_and_vendor_consent_signals(self):
        html = ("<script>fbq('consent','revoke');fbq('init','1',{em:'x'});"
                "window.uetq.push('consent','default',{'ad_storage':'denied'});"
                "pa.consent.setMode('essential');ttq.grantConsent();gtag('set','user_data',{email:e});</script>")
        js = '''var data = {"resource": {"version":"1","macros":[{"function":"__e"},{"function":"__v","vtp_name":"email"},
{"function":"__awec","vtp_mode":"MANUAL","vtp_email":["macro",1]}],
"tags":[{"function":"__html","tag_id":1,"vtp_html":%s},
{"function":"__awud","tag_id":2,"vtp_userDataVariable":["macro",2],"vtp_conversionId":"1"},
{"function":"__baut","tag_id":3,"vtp_c_consentUpdates":false,"vtp_c_enhancedConversion":true},
{"function":"__awct","tag_id":4,"vtp_enableEnhancedConversion":false}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.js"}],"rules":[[["if",0],["add",0,1,2,3]]]}};''' % json.dumps(html)
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        sig = {t["id"]: t.get("signals") or {} for t in view["tags"]}
        consent = " | ".join(sig["1"]["consent_api"])
        for expected in ("fbq consent revoke", "uetq consent default", "setMode(essential)", "ttq.grantConsent"):
            self.assertIn(expected, consent)
        self.assertTrue(any("advanced matching" in x for x in sig["1"]["user_data"]))
        self.assertTrue(any("gtag user_data" in x for x in sig["1"]["user_data"]))
        self.assertTrue(any("email={{dataLayer:email}}" in x for x in sig["2"]["user_data"]))
        self.assertTrue(any("c_consentUpdates=False" in x for x in sig["3"]["consent_api"]))
        self.assertTrue(any("c_enhancedConversion = true" in x for x in sig["3"]["user_data"]))
        self.assertNotIn("user_data", sig["4"])  # available but disabled: not a signal

    def test_personal_data_sent_as_parameter_or_user_property(self):
        """An e-mail read in a form field and sent as a GA4 user property is flagged; a constant or a
        user-provided data variable is not flagged this way."""
        js = '''var data = {"resource": {"version":"1","macros":[{"function":"__e"},
{"function":"__d","vtp_elementSelector":"#email","vtp_attributeName":"value","vtp_selectorType":"CSS"},
{"function":"__v","vtp_name":"phone_sha256"},{"function":"__v","vtp_name":"gtm.elementUrl"}],
"tags":[{"function":"__gaawe","tag_id":1,"vtp_eventName":"lead","vtp_measurementIdOverride":"G-XXXXXXXXXX",
"vtp_userProperties":["list",["map","name","Adresse mail","value",["macro",1]]],
"vtp_eventSettingsTable":["list",["map","parameter","phone","parameterValue",["macro",2]],
["map","parameter","link","parameterValue",["macro",3]],["map","parameter","method","parameterValue","email"]]}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.js"}],"rules":[[["if",0],["add",0]]]}};'''
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        ud = view["tags"][0]["signals"]["user_data"]
        self.assertTrue(any("'Adresse mail' as a user property" in x and "in clear (read in the page)" in x
                            and "Google's terms" in x for x in ud), ud)
        self.assertTrue(any("'phone' as a parameter" in x and "hashed by the variable" in x for x in ud), ud)
        self.assertEqual(len(ud), 2, ud)  # 'method' = constant 'email', 'link' = a URL: not personal data
        # export: the variable's type gives the source
        P = lambda k, v, typ="TEMPLATE": {"type": typ, "key": k, "value": v}
        cv = {"container": {"publicId": "GTM-XXXXXXX"},
              "variable": [{"variableId": "1", "name": "Email", "type": "d", "parameter": [P("elementSelector", "#email")]},
                           {"variableId": "2", "name": "UPD", "type": "awec", "parameter": [P("mode", "MANUAL"), P("email", "{{Email}}")]}],
              "tag": [{"tagId": "1", "name": "GA4 lead", "type": "gaawe", "firingTriggerId": ["2147479553"], "parameter": [
                  P("eventName", "lead"), P("measurementIdOverride", "G-XXXXXXXXXX"),
                  {"type": "LIST", "key": "userProperties", "list": [{"type": "MAP", "map": [P("name", "email"), P("value", "{{Email}}")]}]},
                  {"type": "LIST", "key": "eventSettingsTable", "list": [{"type": "MAP", "map": [
                      P("parameter", "user_data"), P("parameterValue", "{{UPD}}")]}]}]}]}
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "export.json", json.dumps({"exportFormatVersion": 2, "containerVersion": cv})))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        ud = view["tags"][0]["signals"]["user_data"]
        self.assertTrue(any("'email' as a user property = {{Email}} (DOM element), in clear (read in the page)" in x
                            for x in ud), ud)
        self.assertFalse(any("'user_data' as" in x for x in ud), ud)

    def test_signals_in_matomo_and_tag_commander_tags(self):
        _, mtm = extract(example("mtm_client_code_example.js"))
        self.assertTrue(any("setConsentGiven" in x for t in mtm["tags"]
                            for x in (t.get("signals") or {}).get("consent_api", [])))
        text = read(example("tagcommander_client_code_example.js"))
        marker = "executeTag111_1234_5:function(el,p){"
        self.assertIn(marker, text)
        with tempfile.TemporaryDirectory() as tmp:
            _, tc = extract(write(tmp, "tc.js", text.replace(marker, marker + "fbq('consent','revoke');")))
        tag = [t for t in tc["tags"] if t["id"] == "111"][0]
        self.assertIn("Meta consent API: fbq consent revoke", tag["signals"]["consent_api"])

    def test_script_noise_issue_22(self):
        """Issue #22 (real pre-audits, 2026-12-16): Google tag settings without destination are container-wide, they
        apply to the destination tags' destinations, not to Google tags loaded by a Google tag tag; the gallery Meta
        template's consent field is translated (grant before init unless exactly false); settings whose off value is
        the default and says nothing about consent are no longer listed."""
        import extract_container as ec
        settings = [{"id": "196", "type": "ogt_auto_events", "label": "events collected automatically", "destination": None},
                    {"id": "200", "type": "ccd_ads_first", "label": "processing step", "destination": "AW-222222222"}]
        tags = [{"id": "133", "type": "__googtag", "params": {"tagId": "G-XXXXXXXXXX"}},
                {"id": "188", "type": "__dest_aw", "params": {}, "destination": {"destination_id": "AW-222222222"}}]
        notes = []
        ec.scope_container_settings(settings, tags, [tags[1]], notes)
        self.assertEqual(settings[0]["applies_to"], ["AW-222222222"])
        self.assertNotIn("applies_to", settings[1])
        self.assertIn("apply to the destinations connected by destination tags (AW-222222222)", notes[0])
        self.assertIn("Google tag tag (G-XXXXXXXXXX) keep their own settings", notes[0])
        row = {}
        ec.setting_signals(row, {"pixelId": "111111111111111", "consent": True, "dpoLDU": False})
        sig = row["signals"]["consent_api"]
        self.assertTrue(any("fbq('consent','grant') before init" in x for x in sig), sig)
        self.assertFalse(any("consent-related settings" in x for x in sig), sig)  # dpoLDU off is silent
        row = {}
        ec.setting_signals(row, {"pixelId": "111111111111111", "consent": "false"})
        self.assertIn("revoke", row["signals"]["consent_api"][0])
        row = {}
        ec.setting_signals(row, {"enableUrlPassthrough": False, "enableConsentMode": False})
        self.assertEqual(row["signals"]["consent_api"], ["consent-related settings of the tag: enableConsentMode=False"])
        row = {}
        ec.setting_signals(row, {"enableUrlPassthrough": True})
        self.assertIn("enableUrlPassthrough=True", row["signals"]["consent_api"][0])

    def test_blocker_checks(self):
        """Issue #25 and #17 (real pre-audits, 2026-12-16 and 17): a blocker covering its trigger (tag 60 of the example
        container), blockers on gtm.click or gtm.dom for a gtm.linkClick or gtm.js trigger, which never apply."""
        _, view = extract(example("gtm_client_code_example.js"))
        self.assertTrue(any(c.startswith("tag 60 never fires") for c in view["checks"]), view["checks"])
        import extract_container as ec
        rows = [{"id": "1", "firing": [{"if": ["{{event}} = gtm.linkClick", "[listener __lcl 1_2]"], "unless": []}],
                 "blocking": [{"if": ["{{event}} = gtm.click", "{{dataLayer:gtm.elementClasses}} contains a"], "unless": []},
                              {"if": ["{{event}} = gtm.click", "{{dataLayer:gtm.elementClasses}} contains b"], "unless": []}]},
                {"id": "2", "firing": [{"if": ["{{event}} = purchase"], "unless": []}],
                 "blocking": [{"if": ["{{event}} = purchase", "{{cookie:x}} contains y"], "unless": []}]},
                {"id": "3", "firing": [{"if": ["{{event}} = gtm.js"], "unless": []}],
                 "blocking": [{"if": ["{{event}} = gtm.js", "{{url.PATH}} contains /a"], "unless": []},
                              {"if": ["{{event}} = gtm.dom", "{{dataLayer:viewId}} = search"], "unless": []}]}]
        out = "\n".join(ec.blocker_checks(rows))
        self.assertIn("2 blockers of tag 1 can never apply: they fire on gtm.click", out)
        self.assertIn("blocker of tag 3 can never apply: it fires on gtm.dom", out)
        self.assertNotIn("tag 2", out)  # a blocker narrower than its trigger is a normal exception
        export = [{"id": "9", "firing": [{"type": "CUSTOM_EVENT", "conditions": ["{{_event}} EQUALS lead", "{{Page Path}} CONTAINS /a"]}],
                   "blocking": [{"type": "CUSTOM_EVENT", "conditions": ["{{_event}} MATCH_REGEX .*", "{{Page Path}} CONTAINS /a"]}]}]
        self.assertTrue(ec.blocker_checks(export)[0].startswith("tag 9 never fires"))

    def test_placeholder_consent_vendor_test_host_unused_checks(self):
        """Issue #17 (real pre-audits, anonymised): YOUR_TAG_ID in a custom HTML tag; G-XXXXXX behind a server container
        (a note, not a check); a Google Ads conversion waiting for the Meta service of tarteaucitron; firing conditions on a
        preproduction host; a variable nothing uses."""
        import extract_container as ec
        rows = [{"id": "4", "type": "__html", "params": {"html": "<script>pixel('init','YOUR_TAG_ID')</script>"}},
                {"id": "5", "type": "__gaawe", "params": {"measurementIdOverride": "G-XXXXXX"}},
                {"id": "6", "type": "__gaawe", "params": {"measurementIdOverride": "G-XXXXXXXXXX"}}]
        checks, notes = ec.placeholder_checks(rows)
        self.assertEqual(len(checks), 2, checks)
        self.assertIn("placeholder ID YOUR_TAG_ID in tags 4", checks[1] + checks[0])
        rows[1]["signals"] = {"server_side": ["GA4 event routed to the server endpoint https://sgtm.example-shop.com"]}
        checks, notes = ec.placeholder_checks(rows)
        self.assertEqual([c for c in checks if "G-XXXXXX " in c], [])
        self.assertIn("placeholder measurement ID G-XXXXXX in tags 5", notes[0])
        tags = [{"id": "50", "type": "__awct", "params": {}, "firing": [{"if": [
                    "{{cookie:tarteaucitron}} contains !facebookpixel=true", "{{event}} = gtm.linkClick",
                    "{{url.HOST}} = preprod.example-shop.com"], "unless": []}]},
                {"id": "51", "type": "__awct", "params": {}, "firing": [{"if": [
                    "{{cookie:tarteaucitron}} contains !googleads=true", "{{url.HOST}} does not equal test.example-shop.com"],
                    "unless": []}]},
                {"id": "52", "type": "__html", "params": {"html": "<script>ttq.track('x')</script>"}, "firing": [{"if": [
                    "{{cookie:cmp}} contains marketing"], "unless": []}]}]
        out = ec.consent_vendor_checks(tags)
        self.assertEqual(len(out), 1, out)
        self.assertIn("tag 50 (Google Ads) waits for the consent of another vendor's CMP service (Meta)", out[0])
        hosts = ec.test_host_checks(tags)
        self.assertIn("preprod.example-shop.com", hosts[0])
        self.assertNotIn("test.example-shop.com", hosts[0])
        macros = [{"function": "__e"}, {"function": "__k", "vtp_name": "old_cmp"}, {"function": "__u", "vtp_component": "URL"},
                  {"function": "__v", "vtp_name": "price"}, {"function": "__jsm", "vtp_javascript": ["template", ["macro", 3]]}]
        tags_raw = [{"function": "__html", "vtp_html": ["template", ["macro", 4]]}]
        preds = [{"function": "_eq", "arg0": ["macro", 0], "arg1": "gtm.js"}]
        out = ec.unused_client_variables(macros, tags_raw, preds)
        self.assertEqual(len(out), 1)
        self.assertIn("m1 cookie:old_cmp", out[0])
        self.assertNotIn("m2", out[0])  # a URL variable may be an enabled built-in
        self.assertNotIn("m3", out[0])  # used through the JS variable m4

    def test_lot_d_script_checks(self):
        """R21 a template that only builds user_data is not reading it; R8 gtm.* keys, cascade; R11 alternation, MTM
        equals against a pattern, identical GTM tags, endpoint without protocol, defaults set by a CMP template."""
        import extract_container as ec
        self.assertEqual(ec.template_reads("const b = {user_data: {client_ip_address: getEventData('ip_override')}};"
                                           " b.user_data = {};"), ["ip_override"])
        self.assertEqual(ec.template_reads("const e = getEventData('user_data.sha256_email_address');"), ["user_data"])
        macros = [{"function": "__e"}, {"function": "__v", "vtp_name": "gtm.elementUrl"}, {"function": "__v", "vtp_name": "old"}]
        out = ec.unused_client_variables(macros, [], [])
        self.assertNotIn("gtm.elementUrl", out[0])
        self.assertIn("old", out[0])
        cv = {"tag": [{"tagId": "1", "type": "html", "firingTriggerId": ["10"], "parameter": []}],
              "trigger": [{"triggerId": "10", "name": "used"},
                          {"triggerId": "11", "name": "unused", "filter": [{"parameter": [{"key": "arg0", "value": "{{DLV a}}"}]}]}],
              "variable": [{"variableId": "1", "name": "DLV a", "type": "v", "parameter": [{"key": "name", "value": "a"}]},
                           {"variableId": "2", "name": "DLV b", "type": "v", "parameter": [{"key": "name", "value": "b"}]}]}
        line = ec.unused_export_elements(cv, [])[0]
        self.assertIn("variables referenced nowhere: DLV b", line)
        self.assertIn("variables used only by unused triggers or unused variables: DLV a", line)
        for s, hit in (("(Erreur 404)|(Error 404)", True), ("a|b", True), ("Accueil | Site", False)):
            self.assertEqual(bool(ec.REGEX_LIKE_RE.search(s)), hit, s)
        mtm = ec._mtm_checks([{"id": "1", "type": "Matomo", "status": "active", "fire": ["7"], "block": [], "sig": "x"}],
                             {"7": {"type": "Click", "conds": [("ClickUrl", "Click URL", "equals", "javascript"),
                                                               ("ClickUrl", "Click URL", "regexp", "^(http(s?):|www\\.)"),
                                                               ("PageTitle", "Page title", "not_equals", "(Erreur 404)|(Error 404)")]}},
                             [])
        self.assertTrue([c for c in mtm if c.startswith("contradictory conditions") and "regexp" in c], mtm)
        self.assertTrue([c for c in mtm if "negated condition is always true" in c], mtm)
        row = {"type": "__gaawe", "status": "active", "params": {"eventName": "click"}, "firing": [{"if": ["x"]}], "blocking": []}
        rows = [dict(row, id="5"), dict(row, id="6"), dict(row, id="7", params={"eventName": "other"})]
        self.assertEqual(ec.identical_tag_checks(rows), ["identical tags (same type, settings, firing and blocking "
                                                         "triggers): 5, 6, each event sent 2 times"])
        gt = {"id": "9", "type": "__googtag", "params": {"tagId": "G-XXXXXXXXXX", "configSettingsTable":
              [{"map": [{"key": "parameter", "value": "server_container_url"},
                        {"key": "parameterValue", "value": "sgtm.example-shop.com"}]}]}}
        self.assertTrue(ec.endpoint_protocol_checks([gt]) and "without https://" in ec.endpoint_protocol_checks([gt])[0])
        gt2 = {"id": "9", "type": "__googtag", "params": {"server_container_url": "https://sgtm.example-shop.com"}}
        self.assertEqual(ec.endpoint_protocol_checks([gt2]), [])
        cmp_t = {"id": "3", "type": "__cvt_123", "status": "active", "params": {"defaultSettings":
                 [{"analytics_storage": "denied", "ad_storage": "denied"}]}, "firing": [], "signals": {}}
        html = {"id": "4", "type": "__html", "status": "active", "params": {}, "firing": [],
                "signals": {"consent_api": ["Google Consent Mode: gtag consent default"]}}
        self.assertTrue([c for c in ec.google_tag_checks([cmp_t, html]) if c.startswith("several Consent Mode defaults")])

    def test_compare_specs_across_languages(self):
        """R22: a verdict or status in another language is the same; no shared id and no match: a note says why."""
        old = {"findings": [{"id": "f-1", "title": "1. To fix: tag 60 never fires"}, {"title": "2. To watch: leftovers"}],
               "tags": [{"platform": "GTM", "id": "60", "status": "Active"}]}
        new = {"findings": [{"id": "f-1", "title": "1. À corriger : la balise 60 ne part jamais"},
                            {"title": "2. À surveiller : restes"}], "tags": [{"platform": "GTM", "id": "60", "status": "Actif"}]}
        ch = merge_views.compare_specs(old, new)
        self.assertFalse([c for c in ch if c["change"] in ("verdict changed", "tag status changed")], ch)
        self.assertEqual({c["change"] for c in ch}, {"finding added", "finding removed"})
        old2 = {"findings": [{"title": "1. To fix: tag 60 never fires"}]}
        new2 = {"findings": [{"title": "1. À corriger : la balise 60 ne part jamais"}]}
        self.assertEqual(merge_views.compare_specs(old2, new2)[0]["change"], "note")

    def test_key_read_by_get_purchase_event_and_tarteaucitron_services(self):
        """R23: a leftover variable whose key a custom HTML tag reads with dataLayer.get says so; R24: a Google Ads
        conversion on a purchase event with a neutral value key and no order ID is checked, not one on the start of the
        checkout; R26: every service of a tarteaucitron push is listed."""
        import extract_container as ec
        macros = [{"function": "__e"}, {"function": "__v", "vtp_name": "vendorsConsent"}, {"function": "__v", "vtp_name": "old"}]
        tags_raw = [{"function": "__html", "tag_id": 20,
                     "vtp_html": "<script>var v=google_tag_manager['GTM-X'].dataLayer.get('vendorsConsent');</script>"}]
        out = ec.unused_client_variables(macros, tags_raw, [])
        self.assertIn("m1 dataLayer:vendorsConsent (its key vendorsConsent is still read by dataLayer.get in tag(s) 20)", out[0])
        self.assertNotIn("old (its key", out[0])
        cv = {"tag": [{"tagId": "7", "type": "html", "parameter": [{"key": "html", "value": "<script>dataLayer.get(\"k\")</script>"}]}],
              "trigger": [], "variable": [{"variableId": "1", "name": "DLV k", "type": "v", "parameter": [{"key": "name", "value": "k"}]}]}
        self.assertIn("DLV k (its key k is still read by dataLayer.get in tag(s) 7)", ec.unused_export_elements(cv, [])[0])
        rows = [{"id": "20", "type": "__awct", "params": {"conversionValue": "{{DLV:ecommerce.value}}"},
                 "firing": [{"if": ["{{event}} = checkout_completed"], "unless": []}]},
                {"id": "21", "type": "__awct", "params": {"conversionValue": "{{DLV:checkout.totalPrice}}"},
                 "firing": [{"if": ["{{event}} = checkout_started"], "unless": []}]},
                {"id": "22", "type": "__awct", "params": {"conversionValue": "{{DLV:ecommerce.value}}", "orderId": "{{DLV:id}}"},
                 "firing": [{"if": ["{{event}} = purchase"], "unless": []}]}]
        out = [c for c in ec.google_tag_checks(rows) if "order ID" in c]
        self.assertEqual(len(out), 1, out)
        self.assertIn("conversion 20", out[0])
        found = ec.scan_signals("(tarteaucitron.job = tarteaucitron.job || []).push('facebookpixel', 'gtag');")
        self.assertIn("tarteaucitron service loaded by the CMP itself: facebookpixel, gtag", found["consent_api"])

    def test_unset_page_element_in_condition_is_noted(self):
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"},{"function":"__d","vtp_elementSelector":"#email","vtp_attributeName":"value","vtp_selectorType":"CSS"}],
"tags":[{"function":"__awct","tag_id":5}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.js"},{"function":"_re","arg0":["macro",1],"arg1":".+"}],
"rules":[[["if",0,1],["add",0]]]}};"""
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertTrue(any("page element" in n and "absent element" in n for n in view["notes"]), view["notes"])

    def test_regex_pattern_under_plain_operator_is_checked(self):
        # client code: blocker on event ".*" compared with "=" (regex box unchecked), and the same with _re
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"},{"function":"__k","vtp_name":"cmp"}],
"tags":[{"function":"__awct","tag_id":5},{"function":"__awct","tag_id":6}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.js"},{"function":"_eq","arg0":["macro",0],"arg1":".*"},
{"function":"_re","arg0":["macro",0],"arg1":".*"},{"function":"_cn","arg0":["macro",1],"arg1":"ads"}],
"rules":[[["if",0],["add",0,1]],[["if",1],["unless",3],["block",0]],[["if",2],["unless",3],["block",1]]]}};"""
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len([c for c in view["checks"] if c.startswith("regex pattern")]), 1, view["checks"])
        self.assertIn("{{event}} = .*", view["checks"][0])
        self.assertIn("blocks tags 5", view["checks"][0])
        self.assertIn("Checks   : 1 to look at", proc.stdout)
        # export: the same on a blocker trigger, the example container itself has none
        d = json.loads(read(example("gtm_interface_export_example.json")))
        trig = [t for t in d["containerVersion"]["trigger"] if t["triggerId"] == "5"][0]
        trig["customEventFilter"] = [{"type": "EQUALS", "parameter": [
            {"type": "TEMPLATE", "key": "arg0", "value": "{{_event}}"}, {"type": "TEMPLATE", "key": "arg1", "value": ".*"}]}]
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "export.json", json.dumps(d)))
            proc0, view0 = extract(example("gtm_interface_export_example.json"))
        regex = lambda v: [c for c in v["checks"] if c.startswith("regex pattern")]
        self.assertEqual(regex(view0), [])
        self.assertEqual(len(regex(view)), 1, view["checks"])
        self.assertIn("#5: {{_event}} EQUALS .*; blocks tags 40", regex(view)[0])

    def test_trigger_groups_and_listeners_are_resolved(self):
        # group 1_9 = page view + CMP consent event; listener 1_4 used by a tag, listener 1_7 and group 1_8 unused
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"},{"function":"__v","vtp_name":"gtm.triggers"}],
"tags":[{"function":"__awct","tag_id":5},{"function":"__gaawe","tag_id":6},
{"function":"__tg","vtp_triggerIds":["list","1_9_3","1_9_2147479553"],"vtp_uniqueTriggerId":"1_9","tag_id":20},
{"function":"__tg","vtp_isListeningTag":true,"vtp_firingId":"1_9_3","tag_id":21},
{"function":"__tg","vtp_isListeningTag":true,"vtp_firingId":"1_9_2147479553","tag_id":22},
{"function":"__fsl","vtp_uniqueTriggerId":"1_4","tag_id":23},{"function":"__evl","vtp_uniqueTriggerId":"1_7","tag_id":24},
{"function":"__tg","vtp_triggerIds":["list","1_8_3"],"vtp_uniqueTriggerId":"1_8","tag_id":25}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.js"},{"function":"_eq","arg0":["macro",0],"arg1":"cmp_marketing"},
{"function":"_eq","arg0":["macro",0],"arg1":"gtm.triggerGroup"},{"function":"_re","arg0":["macro",1],"arg1":"(^$|((^|,)1_9($|,)))"},
{"function":"_eq","arg0":["macro",0],"arg1":"gtm.formSubmit"},{"function":"_re","arg0":["macro",1],"arg1":"(^$|((^|,)1_4($|,)))"}],
"rules":[[["if",0],["add",2,4,5,6,7]],[["if",1],["add",3]],[["if",2,3],["add",0]],[["if",4,5],["add",1]]]}};"""
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tag5 = [t for t in view["tags"] if t["id"] == "5"][0]
        cond = " ".join(tag5["firing"][0]["if"])
        self.assertIn("trigger group 1_9: all of ({{event}} = cmp_marketing) + ({{event}} = gtm.js)", cond)
        tag6 = [t for t in view["tags"] if t["id"] == "6"][0]
        self.assertIn("[listener __fsl 1_4]", " ".join(tag6["firing"][0]["if"]))
        unused = [n for n in view["notes"] if n.startswith("Listeners and trigger groups that no tag uses")]
        self.assertEqual(len(unused), 1, view["notes"])
        self.assertIn("__evl 1_7", unused[0])
        self.assertIn("trigger group 1_8", unused[0])
        self.assertNotIn("1_4", unused[0])
        self.assertNotIn("1_9", unused[0])
        # a member on the CMP's choice event, with no condition, waits for the choice: no check (issue #21)
        self.assertFalse([c for c in view["checks"] if "trigger group" in c])

    def test_trigger_group_with_a_consent_condition(self):
        """Issue #21: a conversion fired by a trigger group whose member is the CMP's ready event with a consent
        condition reads consent once per page; a later choice is never acted on."""
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"},{"function":"__v","vtp_name":"gtm.triggers"},
{"function":"__v","vtp_name":"consent.marketing"}],
"tags":[{"function":"__awct","tag_id":5,"vtp_conversionId":"1"},
{"function":"__tg","vtp_triggerIds":["list","1_9_3","1_9_4"],"vtp_uniqueTriggerId":"1_9","tag_id":20},
{"function":"__tg","vtp_isListeningTag":true,"vtp_firingId":"1_9_3","tag_id":21},
{"function":"__tg","vtp_isListeningTag":true,"vtp_firingId":"1_9_4","tag_id":22}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"purchase"},{"function":"_eq","arg0":["macro",0],"arg1":"cmp_ready"},
{"function":"_eq","arg0":["macro",0],"arg1":"gtm.triggerGroup"},{"function":"_re","arg0":["macro",1],"arg1":"(^$|((^|,)1_9($|,)))"},
{"function":"_eq","arg0":["macro",2],"arg1":"granted"}],
"rules":[[["if",0],["add",2]],[["if",1,4],["add",3]],[["if",2,3],["add",0]]]}};"""
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm-GTM-ABC1234.js", js))
        tg = [c for c in view["checks"] if "trigger group" in c]
        self.assertEqual(len(tg), 1, view["checks"])
        self.assertIn("tag 5 fires through trigger group 1_9", tg[0])
        # the container ID comes from the file name when the client code does not carry it
        self.assertEqual((view["meta"]["container_public_id"], view["meta"]["container_public_id_from"]),
                         ("GTM-ABC1234", "file name"))
        # export form: the group's members are triggers of their own
        import extract_container as ec
        rows = [{"id": "5", "status": "active", "firing": [{"id": "30", "name": "Group - purchase after consent",
                                                             "type": "TRIGGER_GROUP", "group_of": ["31", "32"]}]}]
        trig = {"31": {"conditions": ["{{_event}} EQUALS purchase"]},
                "32": {"conditions": ["{{_event}} EQUALS cmp_ready", "{{CMP - marketing}} EQUALS true"]}}
        self.assertIn("trigger group Group - purchase after consent", ec.trigger_group_consent_checks(rows, trig)[0])
        # a member on the CMP's own ready event with any other condition (a template variable reading the CMP's
        # cookie): read once, when the CMP fires it (two real pre-audits, 2026-12-16)
        trig["32"]["conditions"] = ["{{_event}} EQUALS tarteaucitronReady", "{{Template - services}} CONTAINS !tiktok=true"]
        self.assertEqual(len(ec.trigger_group_consent_checks(rows, trig)), 1)
        trig["32"]["conditions"] = ["{{_event}} EQUALS cmp_consent_given"]
        self.assertEqual(ec.trigger_group_consent_checks(rows, trig), [])
        trig["32"]["conditions"] = ["{{_event}} EQUALS gtm.js", "{{Page URL}} CONTAINS /checkout"]
        self.assertEqual(ec.trigger_group_consent_checks(rows, trig), [])

    def test_client_view_lists_what_variables_read(self):
        code = "function(){var s=document.querySelector('.step');return s?s.dataset.step:undefined}" + " " * 80 + "//end"
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"},
{"function":"__jsm","vtp_javascript":["template",%s]},
{"function":"__d","vtp_elementSelector":"input#mail","vtp_attributeName":"data-value","vtp_selectorType":"CSS"}],
"tags":[{"function":"__awct","tag_id":5,"vtp_email":["macro",2]}],
"predicates":[{"function":"_eq","arg0":["macro",1],"arg1":"1"}],"rules":[[["if",0],["add",0]]]}};""" % json.dumps(code)
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tag = view["tags"][0]
        self.assertEqual(tag["params"]["email"], "{{DOM:input#mail (attribute data-value)}}")
        self.assertIn("[m1]", tag["firing"][0]["if"][0])  # shortened JS variable, with its index
        m1 = [v for v in view["variables"] if v["id"] == "m1"][0]
        self.assertTrue(m1["code"].endswith("//end"))  # full code in the view

    def test_meta_parameter_builder_is_a_server_side_hint(self):
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"}],
"tags":[{"function":"__cvt_12","tag_id":7,"vtp_pixelId":"1","vtp_enableParamBuilderSdk":true},
{"function":"__html","tag_id":8,"vtp_html":"<script src=\\"https://unpkg.com/meta-capi-param-builder-clientjs/x.js\\"></script>"},
{"function":"__cvt_12","tag_id":9,"vtp_pixelId":"1","vtp_enableParamBuilderSdk":false}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.js"}],"rules":[[["if",0],["add",0,1,2]]]}};"""
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        sig = {t["id"]: (t.get("signals") or {}).get("server_side", []) for t in view["tags"]}
        self.assertTrue(any("parameter builder" in x for x in sig["7"]))
        self.assertTrue(any("parameter builder" in x for x in sig["8"]))
        self.assertEqual(sig["9"], [])

    def test_google_tag_settings_and_destination_in_export(self):
        d = json.loads(read(example("gtm_interface_export_example.json")))
        cv = d["containerVersion"]
        B = lambda k, v: {"type": "BOOLEAN", "key": k, "value": v}
        cv["gtagConfig"] = [
            {"gtagConfigId": "90", "type": "ogt_consent_defaults", "parameter": [
                B("adsToggle", "true"), B("analyticsToggle", "false"),
                {"type": "TEMPLATE", "key": "adsTargetingMode", "value": "ALL"}]},
            {"gtagConfigId": "91", "type": "ogt_dtc", "parameter": [B("preventAnalytics", "true"),
                                                                    B("restrictAdvertisingTransmission", "false")]},
            {"gtagConfigId": "92", "type": "ogt_auto_events", "parameter": [B("enableScroll", "true"),
                                                                            B("enableDownload", "false")]},
            {"gtagConfigId": "93", "type": "ogt_1p_data_v2", "parameter": [B("isEnabled", "true"),
                                                                           B("isAutoEnabled", "false")]},
            {"gtagConfigId": "94", "type": "ogt_cross_domain", "parameter": [{"type": "LIST", "key": "rules", "list": [
                {"type": "MAP", "map": [{"type": "TEMPLATE", "key": "matchType", "value": "ENDS_WITH"},
                                        {"type": "TEMPLATE", "key": "matchValue", "value": "example.com"}]}]}]}]
        cv["tag"].append({"tagId": "99", "name": "Google Ads", "type": "dest_aw", "parameter": [
            {"type": "TEMPLATE", "key": "destinationId", "value": "AW-123"}], "firingTriggerId": ["2"]})
        cv["tag"].append({"tagId": "98", "name": "Old linker", "type": "gclidw", "paused": True, "parameter": [
            B("enableUrlPassthrough", "true")], "firingTriggerId": ["2"]})
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "export.json", json.dumps(d)))
            _, plain = extract(example("gtm_interface_export_example.json"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(plain["google_tag_settings"], [])
        self.assertIn("Gtag set.: none", _.stdout)
        st = {x["type"]: x["summary"] for x in view["google_tag_settings"]}
        self.assertEqual(st["ogt_consent_defaults"],
                         "advertising denied by default (all regions); no denied default for analytics")
        self.assertIn("behavioral analytics data blocked until consent", st["ogt_dtc"])
        self.assertEqual(st["ogt_auto_events"], "on: Scroll | off: Download")
        self.assertEqual(st["ogt_1p_data_v2"], "collection on; automatic detection off; manual selectors off")
        self.assertTrue(st["ogt_cross_domain"].startswith("linker on domains: ENDS_WITH example.com"))
        self.assertIn("not URL passthrough", st["ogt_cross_domain"])
        dest = [t for t in view["tags"] if t["id"] == "99"][0]
        self.assertEqual(dest["destination"], {"destination_id": "AW-123", "product": "Google Ads"})
        self.assertTrue(any("Conversion Linker is not a gap" in n for n in view["notes"]))
        self.assertTrue(any("Conversion Linker 98 had URL passthrough on" in n for n in view["notes"]))

    def test_google_tag_settings_in_client_code_are_not_tags(self):
        url = {"contextValue": {"namespaceType": 1, "keyParts": ["hitData", "page_location"]}}
        rule = json.dumps({"type": 2, "args": [
            {"booleanExpressionValue": {"type": 4, "args": [url, {"stringValue": "^https?://example\\.com"}]}},
            {"booleanExpressionValue": {"type": 5, "args": [
                {"stringValue": "page_view"}, {"contextValue": {"namespaceType": 1, "keyParts": ["eventName"]}}]}}]})
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"}],
"tags":[{"function":"__ogt_consent_defaults","tag_id":10,"vtp_adsToggle":true,"vtp_analyticsToggle":true,
 "vtp_adsTargetingMode":"ALL","vtp_analyticsTargetingMode":"ALL"},
{"function":"__ogt_cross_domain","tag_id":11,"vtp_rules":["list","example\\\\.com$"]},
{"function":"__ccd_ads_conv_marking","tag_id":12,"vtp_instanceDestinationId":"AW-123",
 "vtp_conversionRules":["list",["map","matchingRules",%s,"conversionLabel","LBL"]]},
{"function":"__ccd_ads_first","tag_id":13,"vtp_instanceDestinationId":"AW-123"},
{"function":"__dest_aw","tag_id":14,"vtp_destinationId":"AW-123"},
{"function":"__ecl","tag_id":15},{"function":"__awct","tag_id":16}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.init"}],"rules":[[["if",0],["add",0,1,2,3,4,5,6]]]}};""" % json.dumps(rule)
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(sorted(t["id"] for t in view["tags"]), ["14", "16"])  # settings and __ecl are not tags
        st = {x["type"]: x for x in view["google_tag_settings"]}
        self.assertEqual(st["ogt_consent_defaults"]["summary"],
                         "advertising denied by default (all regions); analytics denied by default (all regions)")
        self.assertTrue(st["ogt_cross_domain"]["summary"].startswith("linker on domains: example\\.com$"))
        self.assertEqual(st["ccd_ads_conv_marking"]["summary"],
                         "label LBL when (hitData.page_location matches regex '^https?://example\\.com' "
                         "AND eventName equals 'page_view')")
        self.assertEqual(st["ccd_ads_first"]["label"], "processing step")
        self.assertEqual([t for t in view["tags"] if t["id"] == "14"][0]["destination"]["product"], "Google Ads")
        self.assertIn("Setting  : Consent Mode default", proc.stdout)
        self.assertNotIn("processing step", proc.stdout)
        self.assertEqual(view["checks"], [])  # domain and page agree: nothing to report

    def test_conversion_rule_on_another_host_is_checked(self):
        url = {"contextValue": {"namespaceType": 1, "keyParts": ["hitData", "page_location"]}}
        rule = json.dumps({"type": 2, "args": [
            {"booleanExpressionValue": {"type": 4, "args": [url, {"stringValue": "^https?://ex\u00e9mple\\.com"}]}},
            {"booleanExpressionValue": {"type": 8, "args": [url, {"stringValue": "shop.other.com/quote"}]}}]})
        js = """var data = {"resource": {"version":"1","macros":[{"function":"__e"}],
"tags":[{"function":"__ccd_ads_conv_marking","tag_id":12,"vtp_instanceDestinationId":"AW-123",
 "vtp_conversionRules":["list",["map","matchingRules",%s,"conversionLabel","LBL"]]},{"function":"__awct","tag_id":16}],
"predicates":[{"function":"_eq","arg0":["macro",0],"arg1":"gtm.init"}],"rules":[[["if",0],["add",0,1]]]}};""" % json.dumps(rule)
        with tempfile.TemporaryDirectory() as tmp:
            proc, view = extract(write(tmp, "gtm.js", js))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(view["checks"]), 1, view["checks"])
        self.assertIn("label LBL", view["checks"][0])
        self.assertIn("non-ASCII", view["checks"][0])
        self.assertIn("different hosts", view["checks"][0])

    def test_unreadable_files_stop_with_a_message_not_a_traceback(self):
        text = read(example("gtm_client_code_example.js"))
        snippet = '// google_tag_manager loader\n(function(w,d,s,l,i){})(window,document,"script","dataLayer","GTM-X");'
        with tempfile.TemporaryDirectory() as tmp:
            for name, content in (("truncated.js", text[:2500]), ("snippet.js", snippet)):
                proc, view = extract(write(tmp, name, content))
                self.assertNotEqual(proc.returncode, 0, name)
                self.assertIsNone(view, name)
                self.assertNotIn("Traceback", proc.stderr, name)
                self.assertIn("attachment", proc.stderr, name)


class Workbook(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(read(os.path.join(ROOT, "references", "example_spec.json")))
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "audit.xlsx")

    def tearDown(self):
        self.tmp.cleanup()

    def test_example_spec_builds_in_both_languages(self):
        build_audit_xlsx.build_workbook(self.spec, self.out)
        self.assertEqual(len(openpyxl.load_workbook(self.out).sheetnames), 5)
        fr = copy.deepcopy(self.spec)
        fr["lang"] = "fr"
        en, french = build_audit_xlsx.LABELS["en"]["statuses"], build_audit_xlsx.LABELS["fr"]["statuses"]
        for t in fr["tags"]:
            t["status"] = french[en.index(t["status"])]
        en_v, fr_v = build_audit_xlsx.LABELS["en"]["verdicts"], build_audit_xlsx.LABELS["fr"]["verdicts"]
        for e in fr["summary_findings"]:
            e["verdict"] = fr_v[[v.lower() for v in en_v].index(e["verdict"].lower())]
        build_audit_xlsx.build_workbook(fr, self.out)
        self.assertIn("Synthèse", openpyxl.load_workbook(self.out).sheetnames)

    def test_example_spec_shares_nothing_with_the_scenarios(self):
        """Issue #26: the example spec describes a container of its own, so a scenario run cannot copy its answers
        from it (tag names, hosts, findings)."""
        gtm = [t for t in self.spec["tags"] if t["platform"] == "GTM"]
        marks = [t["name"] for t in gtm] + ["data.example-shop.com", "order.total_display", "product-sku"]
        scen = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenarios")
        for root, _, files in os.walk(scen):
            if os.path.basename(root) != "input" and "/input" not in root:
                continue
            for f in files:
                text = read(os.path.join(root, f))
                for m in marks:
                    self.assertNotIn(m, text, "%s in %s" % (m, os.path.join(root, f)))
        self.assertEqual(sorted(t["id"] for t in gtm), sorted(["3", "5", "6", "8", "9", "11", "12", "14"]))

    def test_server_side_sheet_only_when_asked(self):
        build_audit_xlsx.build_workbook(self.spec, self.out)
        wb = openpyxl.load_workbook(self.out)
        self.assertEqual(wb.sheetnames[-1], "Server-side")
        self.assertEqual(wb["Server-side"]["D4"].value, "purchase")
        del self.spec["server_side"]
        build_audit_xlsx.build_workbook(self.spec, self.out)
        self.assertEqual(len(openpyxl.load_workbook(self.out).sheetnames), 4)
        self.spec["server_side"] = [{"platform": "GTM"}]
        with self.assertRaises(ValueError):
            build_audit_xlsx.build_workbook(self.spec, self.out)

    def test_server_side_sheet_shows_a_server_containers_flows(self):
        """Rows with a direction, destination or consent: those become columns, title and note say 'flows'."""
        self.spec["server_side"] = [
            {"platform": "GTM server", "direction": "incoming", "endpoint": "sgtm.example-shop.com", "tag_id": "client GA4",
             "event": "page_view", "destination": "GA4 client", "parameters": "consent list", "user_data": "", "notes": ""},
            {"platform": "GTM server", "direction": "outgoing", "endpoint": "sgtm.example-shop.com", "tag_id": "32",
             "event": "generate_lead", "destination": "api.vendor-example.com", "parameters": "event, IP, user agent",
             "user_data": "hashed e-mail", "consent": "blocked unless consent_vendors contains vendor", "notes": ""}]
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Server-side"]
        self.assertIn("incoming hits, then outgoing requests", ws["A1"].value)
        self.assertEqual([ws.cell(2, c).value for c in (2, 6, 9)], ["Direction", "Destination", "Consent"])
        self.assertEqual(ws["F4"].value, "api.vendor-example.com")
        self.assertEqual(ws["I4"].value, "blocked unless consent_vendors contains vendor")
        self.assertTrue(any("server to server" in str(c.value) for row in ws.iter_rows(min_row=5) for c in row if c.value))

    def test_live_test_sheet_one_cell_per_destination(self):
        self.spec["live_test"] = {"context": "Fresh session", "columns": ["Server", "Meta"],
                                  "rows": [{"step": "Page view before choice", "consent": "denied",
                                            "cells": ["page_view", "-"], "notes": "works as intended"}]}
        build_audit_xlsx.build_workbook(self.spec, self.out)
        wb = openpyxl.load_workbook(self.out)
        self.assertEqual(wb.sheetnames[-1], "Live test")
        self.assertEqual(wb["Live test"]["D3"].value, "Meta")
        self.assertEqual(wb["Live test"]["C4"].value, "page_view")
        self.spec["live_test"]["rows"][0]["cells"] = ["page_view"]
        with self.assertRaises(ValueError):
            build_audit_xlsx.build_workbook(self.spec, self.out)

    def test_summary_opens_with_verdicts(self):
        self.spec.pop("scope_limits", None)
        self.spec["summary_findings"] = [{"finding": "Email sent in clear", "verdict": "To fix",
                                          "action": "Remove the field", "where": "Consent & Findings"}]
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Summary"]
        self.assertEqual(ws["A6"].value, "Finding")
        self.assertEqual(ws["B7"].value, "To fix")
        self.assertEqual(ws["C7"].value, "Remove the field")
        self.assertEqual(ws["F7"].value, "Consent & Findings")
        self.spec["summary_findings"] = [{"finding": "No verdict"}]
        with self.assertRaises(ValueError):
            build_audit_xlsx.build_workbook(self.spec, self.out)

    def test_summary_detail_names_and_links_the_finding(self):
        self.spec.pop("scope_limits", None)
        self.spec["summary_findings"] = [{"finding": "Display tag never fires", "verdict": "To fix",
                                          "action": "Fix the blocker", "ref": 1}]
        build_audit_xlsx.build_workbook(self.spec, self.out)
        wb = openpyxl.load_workbook(self.out)
        self.assertEqual(wb.sheetnames[:2], ["Summary", "Findings"])
        cell = wb["Summary"]["F7"]
        self.assertTrue(cell.value.startswith("Findings sheet → " + self.spec["findings"][0]["title"]))
        self.assertIn("'Findings'!A3", str(cell.hyperlink.target or cell.hyperlink.location))
        self.assertEqual(wb["Findings"]["A3"].value, self.spec["findings"][0]["title"])
        self.spec["summary_findings"][0]["ref"] = 99
        with self.assertRaises(ValueError):
            build_audit_xlsx.build_workbook(self.spec, self.out)

    def test_scope_limits_on_top_and_links_still_hit_the_finding(self):
        self.spec["scope_limits"] = ["Read: client code only.", "Not tested: purchases."]
        self.spec["summary_findings"] = [{"finding": "x", "verdict": "To fix", "action": "y", "ref": 2}]
        build_audit_xlsx.build_workbook(self.spec, self.out)
        wb = openpyxl.load_workbook(self.out)
        self.assertEqual(wb["Summary"]["A5"].value, "Scope and limits of the audit")
        self.assertEqual(wb["Findings"]["A1"].value, "Scope and limits of the audit")
        target = str(wb["Summary"]["F11"].hyperlink.target or wb["Summary"]["F11"].hyperlink.location)
        row = int(target.split("!A")[1])
        self.assertEqual(wb["Findings"].cell(row=row, column=1).value, self.spec["findings"][1]["title"])

    def test_unknown_inactive_is_not_zero_and_categories_count_active_tags(self):
        self.spec["inactive_unknown"] = ["MTM"]
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Summary"]
        values = [c.value for row in ws.iter_rows() for c in row]
        self.assertIn("unknown", values)
        self.assertTrue(any(isinstance(v, str) and "(excluding MTM: unknown)" in v for v in values))
        self.assertTrue(any(isinstance(v, str) and v.startswith("Active tags by destination") for v in values))

    def test_optional_vendor_id_and_consent_columns(self):
        """Issue #17: the vendor ID and what holds the tag had to go in Notes."""
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Tags"]
        self.assertIsNone(ws["L1"].value)
        self.spec["tags"][0]["vendor_id"] = "G-XXXXXXXXXX"
        self.spec["tags"][1]["consent"] = "Native consent setting: analytics_storage"
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Tags"]
        self.assertEqual((ws["L1"].value, ws["M1"].value), ("Vendor ID", "What holds it until consent"))
        self.assertEqual(ws["L2"].value, "G-XXXXXXXXXX")
        self.assertEqual(ws["M3"].value, "Native consent setting: analytics_storage")
        self.assertTrue(list(ws.tables.values())[0].ref.startswith("A1:M"))

    def test_inactive_unknown_for_every_platform(self):
        """Real MTM pre-audit (2026-12-17): with only client code, the inactive total and the KPI said 0."""
        self.spec["inactive_unknown"] = sorted({t["platform"].split(" #")[0] for t in self.spec["tags"]})
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Summary"]
        rows = [[c.value for c in row] for row in ws.iter_rows()]
        kpi = [r for r in rows if isinstance(r[0], str) and r[0].startswith("Number of inactive tags")][0]
        self.assertEqual(kpi[1], "unknown")
        self.assertNotIn("excluding", kpi[0])
        total = [r for r in rows if r[0] == "Total"][0]
        self.assertEqual(total[3], "unknown")

    def test_live_test_column_groups_must_cover_the_columns(self):
        self.spec["live_test"] = {"columns": ["Server", "Meta", "LinkedIn"],
                                  "column_groups": [{"label": "Sent by the server", "span": 2}, {"label": "Browser tags", "span": 1}],
                                  "rows": [{"step": "Page view", "cells": ["page_view", "PageView", "-"]}]}
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Live test"]
        self.assertEqual(ws["C2"].value, "Sent by the server")
        self.assertEqual(ws["C3"].value, "Server")
        self.spec["live_test"]["column_groups"][1]["span"] = 2
        with self.assertRaises(ValueError):
            build_audit_xlsx.build_workbook(self.spec, self.out)

    def test_old_constats_key_still_accepted(self):
        self.spec["constats"] = self.spec.pop("findings")
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Findings"]
        third = self.spec["constats"][2]["title"]  # the example titles changed; the key's support is what is tested
        self.assertTrue(any(third in str(c.value) for row in ws.iter_rows() for c in row))

    def test_text_starting_with_equals_stays_text(self):
        self.spec["tags"][0]["trigger"] = "= purchase (dataLayer event)"
        build_audit_xlsx.build_workbook(self.spec, self.out)
        cell = openpyxl.load_workbook(self.out)["Tags"]["G2"]
        self.assertEqual((cell.data_type, cell.value), ("s", "= purchase (dataLayer event)"))

    def test_inconsistent_spec_is_refused(self):
        cases = {"status": lambda s: s["tags"][0].update(status="Paused"),
                 "category": lambda s: s["tags"][0].update(category="Unknown"),
                 "consent_rows": lambda s: s["consent_rows"].append([])}
        for word, mutate in cases.items():
            spec = copy.deepcopy(self.spec)
            mutate(spec)
            with self.assertRaises(ValueError, msg=word) as ctx:
                build_audit_xlsx.build_workbook(spec, self.out)
            self.assertIn(word, str(ctx.exception))
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()


import merge_views  # noqa: E402


def view_of(name):
    """View of an example file, as extract_container.py --all --out writes it."""
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "view.json")
        subprocess.run([sys.executable, os.path.join(SCRIPTS, "extract_container.py"), example(name), "--all",
                        "--out", out], capture_output=True, text=True, check=True)
        return json.loads(read(out))


class TestMergeViews(unittest.TestCase):
    """Two levels of audit of one version: client code (pre-audit) + interface export (full audit)."""

    @classmethod
    def setUpClass(cls):
        cls.gc = view_of("gtm_client_code_example.js")
        cls.ge = view_of("gtm_interface_export_example.json")

    def run_cli(self, a, b, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            pa, pb, out = (os.path.join(tmp, n) for n in ("a.json", "b.json", "merged.json"))
            for p, v in ((pa, a), (pb, b)):
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(v, f)
            proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "merge_views.py"), pa, pb, "--out", out]
                                  + list(extra), capture_output=True, text=True)
            merged = json.loads(read(out)) if os.path.exists(out) else None
        return proc, merged

    def test_gtm_names_from_export_infrastructure_from_client_code(self):
        m = merge_views.merge(self.gc, self.ge)
        self.assertEqual(m["version"], "12")
        tags = {t["id"]: t for t in m["tags"]}
        self.assertEqual(tags["30"]["name"], "Google Ads - Purchase conversion")
        self.assertEqual(tags["30"]["sources"], ["export", "client code"])
        only_client = {x["id"]: x["why"] for x in m["merge_report"]["only_in_client_code"]}
        self.assertEqual(set(only_client), {"80", "81"})
        self.assertTrue(all(w.startswith("infrastructure") for w in only_client.values()))
        self.assertEqual(m["merge_report"]["type_mismatch"], [])

    def test_order_of_the_two_views_does_not_matter(self):
        self.assertEqual(merge_views.merge(self.ge, self.gc)["version"], "12")

    def test_mtm_paused_tag_comes_from_the_export(self):
        m = merge_views.merge(view_of("mtm_client_code_example.js"), view_of("mtm_interface_export_example.json"))
        self.assertEqual([(x["id"], x["status"]) for x in m["merge_report"]["only_in_export"]], [("205", "paused")])

    def test_two_versions_are_refused(self):
        e13 = copy.deepcopy(self.ge)
        e13["meta"]["version_id"] = "13"
        proc, merged = self.run_cli(self.gc, e13)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Versions differ", proc.stderr)
        self.assertIsNone(merged)

    def test_two_views_of_the_same_kind_are_refused(self):
        proc, _ = self.run_cli(self.gc, self.gc)
        self.assertNotEqual(proc.returncode, 0)

    def test_destination_tag_and_native_consent(self):
        c, e = copy.deepcopy(self.gc), copy.deepcopy(self.ge)
        c["tags"].append({"platform": "GTM", "id": "90", "type": "__dest_aw", "status": "active", "infrastructure": False,
                          "destination": {"destination_id": "AW-XXXXXXXXX"}})
        e["tags"][3]["consent_native"] = "NEEDED"
        e["tags"][3]["consent_types"] = ["ad_storage"]
        m = merge_views.merge(c, e)
        why = {x["id"]: x["why"] for x in m["merge_report"]["only_in_client_code"]}
        self.assertTrue(why["90"].startswith("destination tag"))
        self.assertEqual(m["merge_report"]["native_consent"][0]["setting"], "NEEDED (ad_storage)")
        # native consent is in both sources: a difference is reported, not taken as new information
        self.assertEqual(m["merge_report"]["consent_mismatch"], [{"id": e["tags"][3]["id"], "client_code": [], "export": ["ad_storage"]}])

    def test_same_native_consent_in_both_sources_is_no_difference(self):
        c, e = copy.deepcopy(self.gc), copy.deepcopy(self.ge)
        tid = e["tags"][3]["id"]
        e["tags"][3]["consent_native"], e["tags"][3]["consent_types"] = "NEEDED", ["ad_storage"]
        next(t for t in c["tags"] if str(t["id"]) == str(tid))["consent_native"] = ["ad_storage"]
        self.assertEqual(merge_views.merge(c, e)["merge_report"]["consent_mismatch"], [])

    def test_tags_csv_is_normalised(self):
        """Issue #17: the Tags table as CSV, with English keys whatever the workbook language, and the container,
        version and source of each tag's platform."""
        import csv as csvmod
        spec = json.loads(read(os.path.join(ROOT, "references", "example_spec.json")))
        fr = copy.deepcopy(spec)
        fr["lang"] = "fr"
        fr["tags"][0]["notes"] = "Ligne 1\r\nligne 2, avec « accents »"
        with tempfile.TemporaryDirectory() as tmp:
            n = build_audit_xlsx.write_tags_csv(fr, os.path.join(tmp, "t.csv"))
            with open(os.path.join(tmp, "t.csv"), encoding="utf-8-sig", newline="") as f:
                rows = list(csvmod.DictReader(f))
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_audit_xlsx.py"),
                                   os.path.join(ROOT, "references", "example_spec.json"), os.path.join(tmp, "a.xlsx"),
                                   "--csv", os.path.join(tmp, "c.csv")], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(os.path.exists(os.path.join(tmp, "c.csv")))
        self.assertEqual(n, len(spec["tags"]))
        self.assertEqual(list(rows[0].keys()), build_audit_xlsx.CSV_KEYS)
        self.assertEqual((rows[0]["container"], rows[0]["version"], rows[0]["platform"]), ("GTM-XXXXXXX", "34", "GTM"))
        self.assertEqual(rows[0]["notes"], "Ligne 1\nligne 2, avec « accents »")
        mtm = [r for r in rows if r["platform"] == "MTM"][0]
        self.assertEqual(mtm["source"], [s for s in spec["sources"] if s["platform"] == "MTM"][0]["source"])

    def test_finding_basis_is_checked_stamped_and_rechecked(self):
        """G13: each finding names the rule it applies (file > exact heading); --stamp writes the skill version and a
        fingerprint per rule; --recheck lists the rules whose section changed or disappeared, not a mere reflow."""
        import shutil
        spec = json.loads(read(os.path.join(ROOT, "references", "example_spec.json")))
        sections = build_audit_xlsx.skill_sections()
        self.assertTrue(all(b["rule"] in sections for f in spec["findings"] for b in f["basis"]))
        self.assertIn('references/families.md > 3. Scattered tags and duplicates > Rarer forms', sections)
        bad = copy.deepcopy(spec)
        bad["findings"][0]["basis"] = [{"rule": "references/families.md > Several ID of one vendor"}]
        with self.assertRaises(ValueError) as e:
            build_audit_xlsx.validate_spec(bad, build_audit_xlsx.LABELS["en"])
        self.assertIn("closest: references/families.md > Several IDs of one vendor", str(e.exception))
        stamped = copy.deepcopy(spec)
        n = build_audit_xlsx.stamp_spec(stamped)
        self.assertEqual(n, sum(len(f["basis"]) for f in spec["findings"]))
        self.assertEqual(stamped["skill_version"], read(os.path.join(ROOT, "VERSION")).strip())
        self.assertEqual(build_audit_xlsx.recheck_spec(stamped), [])
        with tempfile.TemporaryDirectory() as tmp:
            skill = os.path.join(tmp, "skill")
            shutil.copytree(ROOT, skill, ignore=shutil.ignore_patterns("examples", "__pycache__"))
            fam = os.path.join(skill, "references", "families.md")
            text = read(fam)
            text = text.replace("`ANOMALY` when the container proves it, \"to confirm\" when the value comes from the page.",
                                "`ANOMALY` when the container proves it.")
            Path(fam).write_text(text, encoding="utf-8")
            tc = os.path.join(skill, "references", "tag_commander.md")
            Path(tc).write_text(read(tc).replace("### The two polarities (reading trap)", "### Polarities"), encoding="utf-8")
            sk = os.path.join(skill, "SKILL.md")
            Path(sk).write_text(read(sk).replace("### 3. Scattered tags and duplicates\n", "### 3. Scattered tags and duplicates  \n", 1)
                                .replace("\n## Step 4.", "\n\n## Step 4.", 1), encoding="utf-8")   # whitespace only
            rows = build_audit_xlsx.recheck_spec(stamped, skill)
            self.assertEqual(sorted((r[0], r[3]) for r in rows), [(1, "changed"), (5, "missing")])
            path = os.path.join(tmp, "spec.json")
            Path(path).write_text(json.dumps(spec), encoding="utf-8")
            script = os.path.join(ROOT, "scripts", "build_audit_xlsx.py")
            proc = subprocess.run([sys.executable, script, path, os.path.join(tmp, "a.xlsx"), "--stamp"],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(all(b.get("fingerprint") for f in json.loads(read(path))["findings"] for b in f["basis"]))
            proc = subprocess.run([sys.executable, script, "--recheck", path], capture_output=True, text=True)
            self.assertIn("every rule unchanged", proc.stdout)

    def test_finding_ids_and_stamp_layout(self):
        """R16: --stamp gives each finding a stable id, keeps the ids already there, refuses a duplicate; compare_specs
        follows a reworded finding by its id. R17: --stamp rewrites spec.json in the layout it was read in."""
        spec = json.loads(read(os.path.join(ROOT, "references", "example_spec.json")))
        stamped = copy.deepcopy(spec)
        stamped["findings"][1]["id"] = "f-kept01"
        build_audit_xlsx.stamp_spec(stamped)
        ids = [f["id"] for f in stamped["findings"]]
        self.assertEqual(ids[1], "f-kept01")
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(re.match(r"^f-[0-9a-f]{6}$", i) for i in ids if i != "f-kept01"))
        again = copy.deepcopy(stamped)
        again["findings"].insert(0, {"title": "1. To watch: a new finding", "text": "Added at the re-audit."})
        build_audit_xlsx.stamp_spec(again)
        self.assertEqual([f["id"] for f in again["findings"][1:]], ids)   # renumbered findings keep their ids
        dup = copy.deepcopy(stamped)
        dup["findings"][2]["id"] = "f-kept01"
        with self.assertRaises(ValueError) as e:
            build_audit_xlsx.validate_spec(dup, build_audit_xlsx.LABELS["en"])
        self.assertIn("already the id of finding #2", str(e.exception))
        reworded = copy.deepcopy(stamped)
        reworded["findings"][1]["title"] = reworded["findings"][1]["title"] + " (reworded after the client's answer)"
        self.assertEqual(merge_views.compare_specs(stamped, reworded), [])
        script = os.path.join(ROOT, "scripts", "build_audit_xlsx.py")
        for text in (json.dumps(spec, ensure_ascii=False, indent=1) + "\n", json.dumps(spec, indent=4),
                     json.dumps(spec, ensure_ascii=False, indent="\t") + "\n", json.dumps(spec)):
            with tempfile.TemporaryDirectory() as tmp:
                path = write(tmp, "spec.json", text)
                proc = subprocess.run([sys.executable, script, path, os.path.join(tmp, "a.xlsx"), "--stamp"],
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                out = read(path)
                expected = json.loads(out)
                layout = build_audit_xlsx.json_layout(text)
                self.assertEqual(out, build_audit_xlsx.dump_like(expected, layout))
                self.assertEqual(out.count("\n") - text.count("\n") > 0, layout["indent"] is not None)
                self.assertEqual(out.endswith("\n"), text.endswith("\n"))
                self.assertEqual("\\u" in out, "\\u" in text)

    def test_compare_specs_drafts_what_changes(self):
        """Issue #21: a delivered audit updated in place lists what changes (findings, verdicts, tag statuses)."""
        old = json.loads(read(os.path.join(ROOT, "references", "example_spec.json")))
        new = copy.deepcopy(old)
        new["findings"][5]["title"] = new["findings"][5]["title"].replace("To confirm", "To fix")
        removed = new["findings"].pop(3)
        new["tags"][-1]["status"] = "Active"
        got = merge_views.compare_specs(old, new)
        self.assertIn({"change": "verdict changed", "finding": "GTM tag 11 (Criteo) reads the product ID in the page",
                       "from": "To confirm", "to": "To fix"}, got)
        self.assertIn("finding removed", [c["change"] for c in got if c.get("finding") and c["finding"] in removed["title"]])
        self.assertIn("tag status changed", [c["change"] for c in got])
        self.assertEqual(merge_views.compare_specs(old, old), [])

    def test_pre_audit_spec_carried_forward(self):
        # the spec of the example container (the workbook's example spec describes another container, issue #26)
        spec = json.loads(read(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "example_container_spec.json")))
        for t in spec["tags"]:
            if t["platform"] == "GTM":
                t["name"] = "(unnamed) " + t["name"]
                if t["id"] == "70":
                    t["status"] = "Active"
        spec["tags"] = [t for t in spec["tags"] if not (t["platform"] == "GTM" and t["id"] == "60")]
        spec["sources"] = [s for s in spec["sources"] if s["platform"] != "GTM"]
        spec["findings"].append({"title": "9. To confirm: tag 70", "text": "Tag 70 fires on every page.", "highlight": False})
        new, changes, reread = merge_views.carry_spec(spec, merge_views.merge(self.gc, self.ge))
        rows = {t["id"]: t for t in new["tags"] if t["platform"] == "GTM"}
        self.assertEqual(rows["30"]["name"], "Google Ads - Purchase conversion")
        # the pre-audit's label stays in the change list (merged.json), not in the client's notes (2026-12-17)
        self.assertNotIn("Pre-audit description", rows["30"]["notes"])
        self.assertIn({"id": "30", "change": "name", "from": "(unnamed) Google Ads - Purchase conversion",
                       "to": "Google Ads - Purchase conversion"}, changes)
        self.assertEqual(rows["70"]["status"], "Inactive (paused)")
        self.assertEqual(rows["60"]["category"], "To classify")
        self.assertIn("To classify", new["categories"])
        export_rows = [s for s in new["sources"] if s["source"] == "Interface export"]
        self.assertEqual(len(export_rows), 1)
        self.assertEqual(export_rows[0]["generated"], "2026-01-15")  # exportTime of the export, not today
        self.assertNotIn("Pre-audit description", json.dumps(new))
        self.assertIn(9, [x["finding"] for x in reread])
        self.assertNotIn("80", rows)  # infrastructure tags never enter the Tags sheet
        with tempfile.TemporaryDirectory() as tmp:  # the carried spec still builds
            build_audit_xlsx.build_workbook(new, os.path.join(tmp, "full.xlsx"))


class TestCheckCsp(unittest.TestCase):
    """check_csp.py: reading a policy as browsers do, and what the example container needs."""

    @classmethod
    def setUpClass(cls):
        import check_csp
        cls.c = check_csp
        _, cls.view = extract(example("gtm_client_code_example.js"))
        cls.page = "https://www.example-shop.com/checkout"

    def run_page(self, headers, html=None, view=None, tld="fr"):
        view = view or self.view
        products, hosts, notes = self.c.needs(view, tld)
        pols = self.c.read_policies(headers, html)
        return self.c.check_page(self.page, pols, view, products, hosts, html), notes

    def whats(self, res):
        return [f["what"] for f in res["findings"]]

    def test_last_response_and_several_policies(self):
        h = ("HTTP/2 302\ncontent-security-policy: default-src 'none'\n\nHTTP/2 200\n"
             "Content-Security-Policy: img-src 'self', connect-src https://a.example-shop.com\n"
             "content-security-policy-report-only: script-src 'self'\n")
        pols = self.c.read_policies(h)
        self.assertEqual([(p["kind"], sorted(p["directives"])) for p in pols],
                         [("enforced", ["img-src"]), ("enforced", ["connect-src"]), ("report-only", ["script-src"])])
        meta = '<meta http-equiv="Content-Security-Policy" content="connect-src \'self\'; frame-ancestors \'none\'">'
        self.assertEqual(self.c.read_policies("HTTP/2 200\n", meta)[0]["directives"], {"connect-src": ["'self'"]})

    def test_source_matching(self):
        from urllib.parse import urlsplit as u
        page = u(self.page)
        m = self.c.source_matches
        self.assertTrue(m("https://*.google-analytics.com", u("https://region1.google-analytics.com/g/collect"), page))
        self.assertFalse(m("https://*.google-analytics.com", u("https://google-analytics.com/"), page))
        self.assertFalse(m("'self'", u("https://sgtm.example-shop.com/g/collect"), page))   # a subdomain is not 'self'
        self.assertTrue(m("https:", u("https://any.example.org/"), page))
        self.assertFalse(m("https://www.google.com/recaptcha/", u("https://www.google.com/pagead/1p-conversion"), page))
        self.assertTrue(m("www.google.com", u("https://www.google.com/x"), page))
        # no directive and no default-src: allowed; default-src is the fallback
        pol = {"directives": self.c.parse_policy("default-src 'self'")}
        self.assertFalse(self.c.url_allowed(pol, "img-src", u("https://www.google.com/"), page)[0])
        self.assertTrue(self.c.url_allowed({"directives": {}}, "img-src", u("https://www.google.com/"), page)[0])

    def test_nonce_blocks_inline_custom_html_strict_dynamic_does_not(self):
        res, _ = self.run_page("HTTP/2 200\ncontent-security-policy: script-src 'nonce-abc' 'unsafe-inline'\n")
        f = [x for x in res["findings"] if x["what"].startswith("custom HTML")]
        self.assertEqual(f[0]["tags"], ["10", "50", "60"])
        self.assertIn("nonce does not cover them", f[0]["detail"])            # 'unsafe-inline' is ignored with a nonce
        self.assertIn("container loading", self.whats(res))                  # depends on the snippet carrying the nonce
        res, _ = self.run_page("HTTP/2 200\ncontent-security-policy: script-src 'nonce-abc' 'strict-dynamic' 'unsafe-eval'\n")
        self.assertFalse([w for w in self.whats(res) if w.startswith("custom HTML")])

    def test_snippet_nonce_read_in_the_page(self):
        h = "HTTP/2 200\ncontent-security-policy: script-src 'nonce-abc'\n"
        classic = ('<script nonce="abc">(function(w,d,s,l,i){var j=d.createElement(s);'
                   'j.src="https://www.googletagmanager.com/gtm.js?id="+i;})(window,document,"script","dataLayer","GTM-XXXXXXX");</script>')
        aware = classic.replace('j.src=', 'var n=d.querySelector("[nonce]");n&&j.setAttribute("nonce",n.nonce);j.src=')
        res, _ = self.run_page(h, classic)
        f = [x for x in res["findings"] if x["what"] == "container loading"]
        self.assertIn("does not pass the nonce", f[0]["detail"])
        res, _ = self.run_page(h, aware)
        self.assertNotIn("container loading", self.whats(res))
        res, _ = self.run_page(h, classic.replace(' nonce="abc"', ""))
        self.assertIn("has no nonce", [x for x in res["findings"] if x["what"] == "container loading"][0]["detail"])

    def test_js_variables_need_unsafe_eval(self):
        v = copy.deepcopy(self.view)
        v["variables"].append({"id": "m9", "type": "__jsm", "code": "(function(){return 1})()"})
        res, _ = self.run_page("HTTP/2 200\ncontent-security-policy: script-src 'self' 'unsafe-inline' https://www.googletagmanager.com\n", view=v)
        f = [x for x in res["findings"] if x["what"].startswith("Custom JavaScript")]
        self.assertEqual(f[0]["variables"], ["m9"])

    def test_container_blocked_without_its_host(self):
        res, _ = self.run_page("HTTP/2 200\ncontent-security-policy: script-src 'self' 'unsafe-inline'\n")
        f = [x for x in res["findings"] if x["what"] == "container loading"][0]
        self.assertEqual(f["missing"], ["www.googletagmanager.com"])

    def test_products_missing_and_partial_domains(self):
        res, notes = self.run_page("HTTP/2 200\ncontent-security-policy: img-src https://www.google.com; "
                                   "connect-src https://region1.google-analytics.com https://www.google.com\n")
        by = {f["what"]: f for f in res["findings"]}
        self.assertIn("www.googleadservices.com", by["Google Ads"]["missing"]["connect-src"])
        self.assertIn("www.google.fr", by["Google Ads"]["missing"]["img-src"])
        # a policy without script-src-elem: the directive that decides is named, to fix the right one
        res2, _ = self.run_page("HTTP/2 200\ncontent-security-policy: default-src 'self'\n")
        ads2 = [f for f in res2["findings"] if f["what"] == "Google Ads"][0]
        self.assertIn("script-src-elem (falls back to default-src)", ads2["missing"])
        self.assertIn("*.google-analytics.com (only some subdomains listed)", by["Google Analytics 4"]["partial"]["connect-src"])
        # the server-side endpoint of the example (sgtm subdomain) must be listed by name
        ss = [f for f in res["findings"] if f["what"].startswith("Server-side endpoint")][0]
        self.assertEqual(ss["missing"]["connect-src"], ["sgtm.example-shop.com"])
        self.assertIn("Google Ads", by)
        _, notes = self.run_page("HTTP/2 200\n", tld="")
        self.assertTrue(any("--google-tld" in n["note"] for n in notes))

    def test_report_only_and_no_policy_block_nothing(self):
        res, _ = self.run_page("HTTP/2 200\ncontent-security-policy-report-only: default-src 'self'\n")
        self.assertEqual(len(res["findings"]), 1)                            # one line, not one per product
        self.assertFalse(res["findings"][0]["blocks"])
        self.assertIn("Google Ads", res["findings"][0]["what"])
        res, _ = self.run_page("HTTP/2 200\nserver: x\n")
        self.assertEqual(res["findings"][0]["blocks"], None)

    def test_matomo_tracker_host_not_documentation_links(self):
        v = {"tags": [{"id": "5", "type": "__html", "status": "active", "params": {"vtp_html":
             '<script>var u="https://analytics.example-shop.com/";_paq.push(["setTrackerUrl",u+"matomo.php"]);'
             '/* see https://matomo.org/faq/general/faq_146/ */</script>'}}], "variables": [], "server_side": []}
        products, _, _ = self.c.needs(v, "")
        self.assertEqual(list(products), ["Matomo (analytics.example-shop.com)"])

    def test_image_pixels_and_noscript_in_custom_html(self):
        # tag 60 of the example builds an image pixel in JavaScript (new Image().src)
        res, _ = self.run_page("HTTP/2 200\ncontent-security-policy: img-src 'self'\n")
        f = [x for x in res["findings"] if x["what"] == "host read in the code"]
        self.assertEqual([(x["tags"], x["missing"]) for x in f], [(["60"], {"img-src": ["pixel.display-network-example.net"]})])
        v = {"tags": [{"id": "7", "type": "__html", "status": "active", "params": {"vtp_html":
             '<noscript><img src="https://px.vendor-example.com/n.gif"></noscript><img src="https://px2.vendor-example.com/i.gif">'}}],
             "variables": [], "server_side": []}
        res, _ = self.run_page("HTTP/2 200\ncontent-security-policy: img-src 'self'\n", view=v)
        hosts = [h for x in res["findings"] if x["what"] == "host read in the code" for h in x["missing"]["img-src"]]
        self.assertEqual(hosts, ["px2.vendor-example.com"])


class TestReadShopify(unittest.TestCase):
    """read_shopify.py: a Shopify page, the code of a custom pixel, and the cross-check with the container."""

    @classmethod
    def setUpClass(cls):
        import read_shopify
        cls.r = read_shopify
        cls.page = read_shopify.read_page(read(example("shopify_page_example.html")))
        cls.pixel = read_shopify.read_pixel(read(example("shopify_custom_pixel_example.html")))
        scen = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenarios", "shopify-custom-pixel", "input", "gtm.js")
        cls.view = extract(scen)[1]

    def px(self, name):
        return [p for p in self.page["pixels"] if p.get("name") == name or p.get("vendor") == name][0]

    def test_page_pixels_purposes_and_code_address(self):
        self.assertEqual(self.page["country_served"], "FR")
        self.assertEqual(self.page["gtm_in_page"], [])
        g = self.px("Google & YouTube")
        self.assertEqual(g["tag_ids"], ["AW-000000000", "G-XXXXXXXXXX", "GT-XXXXXXX"])
        self.assertFalse(g["consent_held"])
        gtm = self.px("GTM")
        self.assertEqual((gtm["type"], gtm["sandbox"], gtm["purposes"], gtm["consent_held"]), ("CUSTOM", "lax", [], False))
        self.assertEqual(gtm["code_url"], "https://www.example-shop.com/web-pixels@0000example0000hash/custom/"
                                          "web-pixel-2000000001@7/sandbox/modern/")
        ss = self.px("Server-side checkout dataLayer")
        self.assertTrue(ss["server_side"])
        self.assertFalse(ss["consent_held"])                       # SALE_OF_DATA alone does not wait for analytics/marketing
        meta = self.px("Meta (to confirm)")
        self.assertTrue(meta["consent_held"])
        self.assertEqual((meta["vendor_id"], meta["vendor_id_in_page"]), ("000000000000000", False))
        self.assertEqual(self.page["shopify_own_pixels"], 2)        # Shopify's own pixels are counted, not listed
        self.assertFalse([p for p in self.page["pixels"] if p["id"].startswith("shopify-")])
        self.assertEqual([t["name"] for t in self.page["consent_tools"]], ["Shopify banner"])

    def test_pixel_code(self):
        p = self.pixel
        self.assertEqual((p["loads"], p["tag_ids"]), (["gtm.js"], ["GTM-XXXXXXX"]))
        self.assertIn("page_viewed", p["events_standard"])
        self.assertEqual(p["events_custom"], ["contact_form_submitted"])
        self.assertFalse(p["checkout_only"])
        c = p["consent"]
        self.assertTrue(c["customer_privacy_api"] and c["consent_mode_default"] and c["consent_mode_update"])
        self.assertEqual([(x["key"], x["form"]) for x in c["pushed"]], [("marketingAllowed", "boolean")])

    def test_checkout_only_cmp_cookie_comments_and_wrong_keys(self):
        code = ("// GTM-ZZZZZZZ was the old container\n"
                "if (window.location.href.includes('/checkouts/')) { loadGtm('GTM-YYYYYYY'); }\n"
                "const v = getCookie('axeptio_cookies');\n"
                "analytics.subscribe('checkout_completed', function (e) {});\n"
                "api.customerPrivacy.subscribe('visitorConsentCollected', (event) => {"
                " dataLayer.push({ marketingAllowed: event.customerPrivacy.analyticsAllowed ? 'granted' : 'denied' }); });")
        p = self.r.read_pixel(code)
        self.assertTrue(p["checkout_only"])
        self.assertEqual(p["tag_ids"], ["GTM-YYYYYYY"])          # the commented-out ID is not code
        self.assertEqual(p["consent"]["cmp_cookie_read"], ["axeptio_cookies"])
        self.assertEqual(p["consent"]["wrong_keys"], ["analyticsAllowed"])
        self.assertEqual(p["consent"]["pushed"][0]["form"], "text")

    def test_cross_check_duplicates_and_boolean_against_text(self):
        found = self.r.cross_check(self.page, [self.pixel], self.view)
        whats = [f["what"] for f in found]
        self.assertIn("G-XXXXXXXXXX", [f.get("id") for f in found])
        self.assertIn("AW-000000000", [f.get("id") for f in found])   # the Ads tag holds the ID without AW-
        boolf = [f for f in found if "boolean" in f["what"]]
        self.assertEqual(boolf[0]["where"], ["30", "31"])
        # a pixel that pushes 'granted' / 'denied' matches the container: no finding
        text_pixel = copy.deepcopy(self.pixel)
        text_pixel["consent"]["pushed"][0]["form"] = "text"
        self.assertFalse([f for f in self.r.cross_check(self.page, [text_pixel], self.view) if "boolean" in f["what"]])
        # the Meta app's pixel ID is also the container's Meta tag pixel ID
        self.assertIn(("000000000000000", "same Meta ID loaded by its Shopify app and by the container"),
                      [(f.get("id"), f["what"]) for f in found])
        # a custom pixel's code that loads the same ID is found too
        self.assertIn("custom pixel", [f["what"] for f in self.r.cross_check(
            self.page, [], None, ["fbq('init', '000000000000000');"]) if f.get("id") == "000000000000000"][0])
        self.assertEqual(len(whats), 6)
        # R25: the pixel pushes page_location, which nothing reads: GA4 gets the sandbox frame's address
        self.assertTrue([w for w in whats if w.startswith("the custom pixel pushes page_location") and "sandbox" in w])
        # family 3: the apps and the server-side pixel are sources besides the GTM pixel (scattered)
        scat = [f for f in found if "scattered" in f["what"]][0]
        self.assertEqual(scat["sources"], ["Shopify app Google & YouTube", "Shopify app Meta",
                                           "custom pixel Server-side checkout dataLayer"])
        # the same vendor hard-coded in the theme with another ID: scattered, not a duplicate
        page2 = copy.deepcopy(self.page)
        page2["vendors_in_page"] = self.r.vendors_in("<script>fbq('init', '111111111111111');</script>")
        other = [f for f in self.r.cross_check(page2, [self.pixel], self.view) if f.get("id") == "111111111111111"]
        self.assertIn("another ID", other[0]["what"])
        self.assertIn("theme (hard-coded): Meta", [f for f in self.r.cross_check(page2, [], None) if f.get("sources")][0]["sources"])
        # an export names its variables: a constant's value counts, in a template or inline in client code
        export = {"tags": [{"id": "4", "params": {"tagId": "{{Const - GA4 ID}}"}},
                           {"id": "19", "params": {"tagId": "AW-{{constant:000000000}}"}}],
                  "variables": [{"name": "Const - GA4 ID", "type": "c", "params": {"value": "G-XXXXXXXXXX"}}]}
        self.assertEqual(sorted(f["id"] for f in self.r.cross_check(self.page, [], export) if "Google" in f["what"]),
                         ["AW-000000000", "G-XXXXXXXXXX"])
        # older Google app configurations put the Google tag ID under pixel_id: not a Meta pixel
        old_google = '{"config":"{\\"pixel_id\\":\\"GT-XXXXXXX\\",\\"gtag_events\\":[]}"}'
        self.assertEqual(self.r.app_vendor(old_google), "Google & YouTube")

    def test_app_recognition_by_app_id_then_configuration(self):
        self.assertEqual(self.r.app_vendor('{"accountID":"AbCdEf"}', 123074), "Klaviyo")
        self.assertEqual(self.r.app_vendor('{"pixelCode":"X"}', "4383523"), "TikTok")
        self.assertEqual(self.r.app_vendor('{"accountID":"AbCdEf","webPixelConfig":"x"}', 999), "Klaviyo (to confirm)")
        self.assertEqual(self.r.app_vendor('{"swymApiEndpoint":"https://x"}'), "Swym (to confirm)")
        self.assertIsNone(self.r.app_vendor('{"shopId":"1"}', 999))
        # a wishlist app serves the app itself: listed with the other apps, not as a scattered tracker
        page = copy.deepcopy(self.page)
        page["pixels"].append({"id": "9", "type": "APP", "vendor": "Swym", "app_id": 1350849, "purposes": []})
        found = self.r.cross_check(page, [], None)
        self.assertIn("Shopify app Swym (wishlist)", [f for f in found if "other app" in f["what"]][0]["sources"])
        self.assertNotIn("Shopify app Swym", [f for f in found if "scattered" in f["what"]][0]["sources"])

    def test_async_load_app_scripts(self):
        html = ('<script src="https://cdn.shopify.com/x.js"></script><script>(function() { var isLoaded = false;'
                ' function asyncLoad() { if (isLoaded) return; isLoaded = true; var urls = ['
                '"https:\\/\\/widget.reviews-app.example\\/a.js?shop=s","https:\\/\\/widget.reviews-app.example\\/b.js",'
                '"https:\\/\\/cdn.mail-app.example\\/t.js"]; for (var i = 0; i < urls.length; i++) {} };})();</script>')
        page = self.r.read_page(html)
        self.assertEqual(page["async_load"], {"count": 3, "hosts": ["cdn.mail-app.example", "widget.reviews-app.example"]})
        f = [f for f in self.r.cross_check(page, [], None) if "asyncLoad" in f["what"]][0]
        self.assertTrue(f["what"].startswith("3 app script(s)"))
        self.assertIsNone(self.r.read_page("<html></html>")["async_load"])

    def test_sandbox_reads_against_what_the_pixel_creates(self):
        code = ("analytics.subscribe('product_viewed', (event) => { window.dataLayer.push({ event: 'product_viewed',"
                " data: event.data, client_id: event.clientId, 'page_title': x }); });\n"
                "window.shopName = 'x';\n"
                "j.src='https://www.googletagmanager.com/gtm.js?id='+i;")
        px = self.r.read_pixel(code)
        self.assertEqual(px["datalayer_pushes"], [{"event": "product_viewed", "keys": ["event", "data", "client_id", "page_title"]}])
        self.assertEqual(px["globals_set"], ["shopName"])
        client = {"tags": [{"id": "5", "params": {"html": "<script>dataLayer.push({extra_key: 1})</script>"}}],
                  "variables": [{"id": "m1", "type": "__v", "reads": "dataLayer:clientId"},
                                {"id": "m2", "type": "__v", "reads": "dataLayer:data.productVariant.sku"},
                                {"id": "m3", "type": "__j", "reads": "JS variable:data.productVariant.product.vendor"},
                                {"id": "m4", "type": "__j", "reads": "JS variable:Shopify.currency.active"},
                                {"id": "m5", "type": "__j", "reads": "JS variable:document.title"},
                                {"id": "m6", "type": "__j", "reads": "JS variable:shopName"},
                                {"id": "m7", "type": "__v", "reads": "dataLayer:extra_key"},
                                {"id": "m8", "type": "__v", "reads": "dataLayer:gtm.elementUrl"}]}
        allf = self.r.sandbox_read_checks({"gtm_in_page": []}, [px], client)
        found = [f for f in allf if "variable" in f]
        # R25, the other way round: page_title pushed and read by nothing (sandbox title sent), client_id unread
        self.assertIn("the custom pixel pushes page_title, but no Data Layer variable or tag of the container reads it: "
                      "the Google tags send the sandbox frame's title instead of the page's", [f["what"] for f in allf])
        self.assertIn("keys the custom pixel pushes that no Data Layer variable or tag reads: client_id",
                      [f["what"] for f in allf])
        self.assertEqual([(f["variable"], f.get("key") or f.get("global")) for f in found],
                         [("m1", "clientId"), ("m3", "data.productVariant.product.vendor"), ("m4", "Shopify.currency.active")])
        self.assertEqual(found[0]["pushed_instead"], ["client_id"])
        self.assertIn("a Data Layer variable reads it", found[1]["what"])
        self.assertIn("page globals", found[2]["what"])
        # export form: the variable's name and its params
        export = {"tags": [], "variables": [{"name": "DL - client", "type": "v", "params": {"name": "clientId"}}]}
        self.assertEqual([f for f in self.r.sandbox_read_checks({}, [px], export) if "variable" in f][0]["variable"],
                         "DL - client")
        # the container is also in the page: page globals and keys exist, nothing to say
        self.assertEqual(self.r.sandbox_read_checks({"gtm_in_page": ["GTM-XXXXXXX"]}, [px], client), [])
        # the scenario's pixel pushes every key its container reads: no variable finding; only page_location, pushed and
        # read by nothing (R25)
        self.assertEqual([f.get("key") for f in self.r.sandbox_read_checks(self.page, [self.pixel], self.view)],
                         ["page_location"])

    def test_consent_mode_mapping_from_the_pixel(self):
        code = ("gtag('consent', 'default', { ad_storage: 'denied', ad_user_data: 'denied', wait_for_update: 500 });\n"
                "gtag('consent', 'update', { ad_storage: cp.marketingAllowed ? 'granted' : 'denied',"
                " ad_user_data: cp.saleOfDataAllowed ? 'granted' : 'denied',"
                " ad_personalization: (cp.marketingAllowed && cp.saleOfDataAllowed) ? 'granted' : 'denied',"
                " analytics_storage: 'granted' });")
        px = self.r.read_pixel(code)
        upd = {x["type"]: x["follows"] for x in px["consent"]["consent_map"] if x["mode"] == "update"}
        self.assertEqual(upd["ad_user_data"], ["saleOfDataAllowed"])
        self.assertEqual(upd["ad_personalization"], ["marketingAllowed", "saleOfDataAllowed"])
        whats = [f["what"] for f in self.r.consent_map_checks([px])]
        self.assertEqual(len(whats), 2)
        self.assertIn("ad_user_data from saleOfDataAllowed, not from marketingAllowed", whats[0])
        self.assertIn("analytics_storage to granted whatever", whats[1])
        self.assertEqual(self.r.consent_map_checks([self.pixel]), [])   # the scenario's mapping is the expected one

    def test_consent_tool_signatures_not_cookie_lists(self):
        html = ('<script>var s={"cookies":[{"name":"axeptio_cookies"}],"blocklist":["static.axept.io"]};</script>'
                '<script src="https://sdk.privacy-center.org/loader.js"></script>')
        self.assertEqual([t["name"] for t in self.r.read_page(html)["consent_tools"]], ["Didomi"])
        headless = self.r.read_page('<html><script src="https://cdn.shopify.com/x.js"></script></html>')
        self.assertTrue(headless["notes"] and not headless["pixels"])


def mtm_container(tags, triggers, variables):
    """A client-code MTM container built from the anonymised example's header."""
    head = read(example("mtm_client_code_example.js"))
    head = head[:head.index("Templates['")]
    obj = {"id": "XyZ98765", "idsite": 1, "versionName": "t", "revision": 1, "environment": "live",
           "tags": tags, "triggers": triggers, "variables": variables}
    return head + "window.MatomoTagManager.addContainer(" + json.dumps(obj) + ", Templates);})()\n})();\n"


def mtm_var(name, typ, params=None):
    return {"name": name, "type": typ, "lookUpTable": [], "defaultValue": "", "parameters": params or [],
            "Variable": typ + "Variable"}


def mtm_tag(i, fire, block=(), typ="Matomo", params=None, delay=0):
    return {"id": i, "type": typ, "name": "x%d" % i, "parameters": params or {"trackingType": "event", "eventCategory": "c%d" % i},
            "blockTriggerIds": list(block), "fireTriggerIds": list(fire), "fireLimit": "unlimited", "fireDelay": delay,
            "startDate": None, "endDate": None}


def mtm_trig(i, typ, conds=()):
    return {"id": i, "type": typ, "name": typ, "parameters": [], "conditions": list(conds)}


class TestMtmExtraction(unittest.TestCase):
    """Matomo Tag Manager: variables and their names, configuration summary, mechanical checks (pre-audits of
    2026-12-17, anonymised; engine behaviour checked in matomo-org/tag-manager)."""

    def run_mtm(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            return extract(write(tmp, "container_XyZ98765.js", text))

    def test_variables_keep_their_name_from_the_inlined_copies(self):
        js = mtm_var("JS - page type", "CustomJsFunction", {"jsFunction": "function () {\n  return 'a' + 'b';\n}"})
        unused = mtm_var("CustomJsFunction", "CustomJsFunction", {"jsFunction": "function () { return 1; }"})
        listed = [dict(js, name="CustomJsFunction"), unused, mtm_var("PagePath", "PagePath")]
        trig = mtm_trig(1, "PageView", [{"actual": js, "comparison": "equals", "expected": "ab"},
                                        {"actual": mtm_var("PagePath", "PagePath"), "comparison": "starts_with",
                                         "expected": "/fr"}])
        proc, view = self.run_mtm(mtm_container([mtm_tag(10, [1])], [trig], listed))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        by = {v["name"]: v for v in view["variables"]}
        self.assertIn("JS - page type", by)
        self.assertEqual(by["JS - page type"]["used_by"], ["trigger 1"])
        self.assertIn("\n  return", by["JS - page type"]["params"]["jsFunction"])  # code kept whole
        self.assertIn("PagePath", by)
        self.assertIn(None, by)                       # the unused one: no inlined copy, no name
        self.assertIn("JS - page type [JS:", view["triggers"][0]["conditions"][0])
        self.assertIn("without their interface name", proc.stdout)

    def test_matomo_configuration_line_and_consent_tags(self):
        cfg = mtm_var("configMtm", "MatomoConfiguration", {"matomoUrl": "https://analytics.example.org/", "idSite": "1",
                                                          "requireConsent": False, "requireCookieConsent": False,
                                                          "bundleTracker": True, "enableFormAnalytics": True})
        tag = mtm_tag(10, [1], params={"matomoConfig": cfg, "trackingType": "pageview"})
        proc, view = self.run_mtm(mtm_container([tag], [mtm_trig(1, "PageView")], [dict(cfg, name="MatomoConfiguration")]))
        line = [l for l in proc.stdout.splitlines() if l.startswith("Matomo   :")][0]
        self.assertIn("configMtm", line)
        self.assertIn("no consent mechanism in the container*", line)
        self.assertIn("bundleTracker, enableFormAnalytics", line)
        html = mtm_tag(11, [1], typ="CustomHtml", params={"customHtml": {"joinedVariable": [
            "<script>_paq.push(['rememberConsentGiven']);</script>"]}, "htmlPosition": "bodyEnd"})
        proc, view = self.run_mtm(mtm_container([tag, html], [mtm_trig(1, "PageView")], [dict(cfg, name="MatomoConfiguration")]))
        self.assertIn("tag(s) 11 call Matomo consent methods", proc.stdout)
        self.assertRegex(proc.stdout, r"Consent  : tags 11")

    def test_module_switched_on_and_never_off(self):
        """A tag that only enables Heatmap & Session Recording holds nothing back (Matomo FAQ on consent for HSR);
        a disable elsewhere in the container clears the check (anonymised MTM pre-audits of 2026-12-17)."""
        def html(i, code):
            return mtm_tag(i, [2], typ="CustomHtml", params={"customHtml": {"joinedVariable": [code]},
                                                            "htmlPosition": "bodyEnd"})
        triggers = [mtm_trig(1, "PageView"), mtm_trig(2, "CustomEvent")]
        on = html(11, "<script>_paq.push(['HeatmapSessionRecording::enable']);</script>")
        proc, view = self.run_mtm(mtm_container([mtm_tag(10, [1]), on], triggers, []))
        checks = "\n".join(view["checks"])
        self.assertIn("Matomo module switched on by tag(s) 11 (HeatmapSessionRecording::enable)", checks)
        self.assertIn("Consent that only switches on", checks)
        off = html(12, "<script>_paq.push(['HeatmapSessionRecording::disable']);</script>")
        proc, view = self.run_mtm(mtm_container([mtm_tag(10, [1]), on, off], triggers, []))
        self.assertNotIn("switched on", "\n".join(view["checks"]))

    def test_google_tag_checks(self):
        """Real pre-audits (2026-12-16 and 17, anonymised): a page view sent twice (Google tag without
        send_page_view false and a GA4 page_view event), debug_mode left on, a purchase without transaction_id, a
        purchase value without order ID, two Consent Mode defaults."""
        import extract_container as ec
        load = [{"if": ["{{event}} = gtm.js"], "unless": []}]
        rows = [
            {"id": "6", "type": "__googtag", "status": "active", "firing": load,
             "params": {"tagId": "G-XXXXXXXXXX", "configSettingsTable": "[list,[map,parameter,debug_mode,parameterValue,true]]"}},
            {"id": "9", "type": "__gaawe", "status": "active", "firing": load,
             "params": {"eventName": "page_view", "measurementIdOverride": "{{constant:G-XXXXXXXXXX}}"}},
            {"id": "12", "type": "__gaawe", "status": "active", "firing": [{"if": ["{{event}} = purchase"]}],
             "params": {"eventName": "purchase", "sendEcommerceData": "False", "measurementIdOverride": "G-XXXXXXXXXX",
                        "eventSettingsTable": "[list,[map,parameter,value,parameterValue,{{dataLayer:ecommerce.value}}]]"}},
            {"id": "13", "type": "__awct", "status": "active", "firing": [{"if": ["{{event}} = purchase"]}],
             "params": {"conversionValue": "{{dataLayer:ecommerce.purchase.revenue}}", "conversionId": "1"}},
            {"id": "14", "type": "__awct", "status": "active", "firing": [{"if": ["{{event}} = add_to_cart"]}],
             "params": {"conversionValue": "{{dataLayer:cart.total}}", "conversionId": "1"}},
            {"id": "20", "type": "__html", "status": "active", "signals": {"consent_api": ["Google Consent Mode: gtag consent default"]}},
            {"id": "21", "type": "__html", "status": "active", "signals": {"consent_api": ["Google Consent Mode: gtag consent default"]}},
        ]
        out = "\n".join(ec.google_tag_checks(rows))
        self.assertIn("page view sent twice to G-XXXXXXXXXX: Google tag 6", out)
        self.assertIn("GA4 event tag 9", out)
        self.assertIn("debug_mode left on in tag 6", out)
        self.assertIn("GA4 purchase in tag 12 without transaction_id", out)
        self.assertIn("GA4 event 12 sends a value without currency", out)
        self.assertIn("Google Ads conversion 13 reads a purchase value but has no order ID", out)
        self.assertNotIn("conversion 14", out)
        self.assertIn("several Consent Mode defaults in the container (tags 20, 21)", out)
        export_form = json.dumps([{"type": "MAP", "map": [{"type": "TEMPLATE", "key": "parameter", "value": "debug_mode"},
                                                          {"type": "TEMPLATE", "key": "parameterValue", "value": "true"}]}])
        self.assertEqual(ec._settings_table(export_form), {"debug_mode": "true"})
        cut = "[list,[map,parameter,item_name,parameterValue,{{JS:x[m11]}}],[map,parameter,value,parameterValue,{{J\u2026"
        self.assertEqual(set(ec._settings_table(cut)), {"item_name", "value"})
        # client code keeps settings tables whole: a long table still shows its last key (here the currency)
        scen = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenarios", "shopify-sandbox-reads", "input", "gtm.js")
        view = extract(scen)[1]
        t11 = [t for t in view["tags"] if t["id"] == "11"][0]
        self.assertIn("currency", ec._settings_table(t11["params"]["eventSettingsTable"]))
        self.assertFalse([c for c in view["checks"] if "without currency" in c])
        rows[0]["params"]["configSettingsTable"] = "[list,[map,parameter,send_page_view,parameterValue,false]]"
        self.assertNotIn("page view sent twice", "\n".join(ec.google_tag_checks(rows)))
        perms = ec.template_permissions({"inject_script": {"urls": ["https://cdn.example.org/*"]},
                                         "access_globals": {"keys": [{"key": "dataLayer", "read": True, "write": True,
                                                                      "execute": False}]},
                                         "send_pixel": {"urls": ["https://px.example.org/"]}})
        self.assertEqual(perms["access_globals"], ["dataLayer (rw)"])
        self.assertEqual(perms["inject_script"], ["https://cdn.example.org/*"])
        self.assertIn("px.example.org", perms["send_pixel"])
        sig = ec.scan_signals("gtag('consent', 'default', {'ad_storage': 'granted', 'analytics_storage': 'granted'});")
        self.assertIn("Google Consent Mode default values: 'ad_storage': 'granted', 'analytics_storage': 'granted'",
                      sig["consent_api"])

    def test_consent_settings_in_variables_and_cmp_services(self):
        """A gallery template's configuration variable that sets consent (Piano requireConsent, default mode) shows
        in the Consent line; a tag declaring tarteaucitron services gets a consent signal (real pre-audits of
        2026-12-17, anonymised)."""
        import extract_container as ec
        out = ec.variable_consent_settings([
            {"id": "12", "name": "Piano - config", "type": "cvt_123", "params": {"requireConsent": "v2",
                                                                              "consentDefaultMode": "essential",
                                                                              "site": "123"}},
            {"id": "13", "name": "DL - page", "type": "v", "params": {"name": "page_type"}},
            {"id": "14", "name": "configMtm", "type": "MatomoConfiguration", "params": {"requireConsent": True}}])
        self.assertEqual(out, ["Piano - config#12 (consentDefaultMode=essential, requireConsent=v2)"])
        sig = ec.scan_signals("(tarteaucitron.job = tarteaucitron.job || []).push('gtag'); tarteaucitron.job.push(\"googleads\")")
        self.assertEqual(sig["consent_api"], ["tarteaucitron service loaded by the CMP itself: gtag",
                                              "tarteaucitron service loaded by the CMP itself: googleads"])

    def test_blockers_that_last_or_come_too_late(self):
        cls = {"actual": mtm_var("ClickClasses", "ClickClasses"), "comparison": "contains", "expected": "no-track"}
        triggers = [mtm_trig(1, "PageView"), mtm_trig(2, "AllLinksClick"), mtm_trig(3, "AllElementsClick", [cls]),
                    mtm_trig(4, "AllElementsClick")]
        tags = [mtm_tag(10, [2], [3]), mtm_tag(11, [1], [4], typ="CustomHtml",
                                               params={"customHtml": "<script></script>", "htmlPosition": "bodyEnd"}),
                mtm_tag(12, [1], [1])]
        proc, view = self.run_mtm(mtm_container(tags, triggers, []))
        checks = "\n".join(view["checks"])
        self.assertRegex(checks, r"tag 10 fires on repeatable events \(AllLinksClick\).*stays blocked until the page is reloaded")
        self.assertIn("intended when it marks a state for the whole page", checks)
        self.assertRegex(checks, r"tag 11 fires only at page load \(PageView\).*never stops it")
        self.assertIn("tag 12 is blocked by its own firing trigger 1", checks)

    def test_condition_checks_duplicates_and_unused(self):
        path = mtm_var("PagePath", "PagePath")
        triggers = [mtm_trig(1, "PageView", [{"actual": path, "comparison": "contains", "expected": "?utm_source="}]),
                    mtm_trig(2, "PageView", [{"actual": path, "comparison": "not_regexp", "expected": r"\/es\/\?demo\=open"}]),
                    mtm_trig(3, "PageView", [{"actual": path, "comparison": "regexp", "expected": r"^/(fr|en)/?$"}]),
                    mtm_trig(4, "CustomEvent", [{"actual": mtm_var("Event", "DataLayer", {"dataLayerName": "event"}),
                                                 "comparison": "equals", "expected": "a"},
                                                {"actual": mtm_var("Event", "DataLayer", {"dataLayerName": "event"}),
                                                 "comparison": "equals", "expected": "b"}]),
                    mtm_trig(5, "AllLinksClick", [{"actual": mtm_var("ClickDestinationUrl", "ClickDestinationUrl"),
                                                   "comparison": "contains", "expected": "shop.*checkout"}]),
                    mtm_trig(6, "DomReady")]
        tags = [mtm_tag(10, [1]), mtm_tag(11, [2]), mtm_tag(12, [3]), mtm_tag(13, [4]), mtm_tag(14, [5]),
                mtm_tag(15, [3]), mtm_tag(16, [3], params={"trackingType": "event", "eventCategory": "c12"})]
        proc, view = self.run_mtm(mtm_container(tags, triggers, [mtm_var("DataLayer", "DataLayer", {"dataLayerName": "x"})]))
        checks = view["checks"]
        path_checks = [c for c in checks if c.startswith("query string searched in the page path")]
        self.assertEqual(len(path_checks), 2, checks)  # triggers 1 and 2, not the quantifier '?' of trigger 3
        self.assertTrue(any("trigger 4" in c and "contradictory" in c for c in checks), checks)
        self.assertTrue(any("regex pattern under a plain-text comparison" in c and "trigger 5" in c for c in checks), checks)
        self.assertTrue(any(c.startswith("identical tags") and "12, 16" in c for c in checks), checks)
        self.assertIn("triggers used by no tag: 6", checks)
        self.assertTrue(any(c.startswith("variables used by no tag or trigger: dataLayer:x") for c in checks), checks)

    def test_export_has_checks_and_variable_users(self):
        proc, view = extract(example("mtm_interface_export_example.json"))
        self.assertIsNotNone(view["checks"])
        js = [v for v in view["variables"] if v["name"] == "JS - CMP cookie"][0]
        self.assertEqual(js["used_by"], ["trigger 105"])
        self.assertIn("Matomo   : configMtm", proc.stdout)
        self.assertIn("consent required by the configuration (requireConsent)", proc.stdout)


class TestLiveServerHits(unittest.TestCase):
    """Test hits must not reach the client's server-side endpoint unless the user agreed (live_playwright.py)."""

    def setUp(self):
        import live_playwright
        self.lp = live_playwright

    def test_only_scripts_of_the_endpoint_pass_when_hits_are_intercepted(self):
        for t in ("script", "stylesheet", "font"):
            self.assertTrue(self.lp.server_request_kept(t), t)
        for t in ("fetch", "xhr", "ping", "image", "document", "eventsource", "other"):
            self.assertFalse(self.lp.server_request_kept(t), t)  # a hit, the service-worker iframe included

    def test_endpoint_host_and_subdomains_only(self):
        hosts = ["sst.example-shop.com"]
        self.assertTrue(self.lp.host_matches("sst.example-shop.com", hosts))
        self.assertTrue(self.lp.host_matches("eu.sst.example-shop.com", hosts))
        self.assertFalse(self.lp.host_matches("www.example-shop.com", hosts))
        self.assertFalse(self.lp.host_matches("sst.example-shop.com.evil.test", hosts))

    def test_server_answer_lists_the_calls_it_asks_the_browser_to_make(self):
        body = ('event: message\ndata: {"send_pixel":["https://googleads.g.doubleclick.net/pagead/viewthroughconversion/1/?a=1",'
                '"https://www.google.com/pagead/1p-user-list/1/?b=2"]}\n\n'
                'event: message\ndata: {"fetch":{"url":"https://www.facebook.com/tr?id=1"}}\n\n'
                'event: message\ndata: {"response":{"status_code":200}}\n\nnot a data line\ndata: [1,2]\n')
        got = self.lp.parse_server_commands(body)
        self.assertEqual([c["command"] for c in got], ["send_pixel", "send_pixel", "fetch"])
        self.assertEqual(got[2]["url"], "https://www.facebook.com/tr?id=1")
        self.assertEqual(self.lp.parse_server_commands(""), [])


class TestScriptFixes(unittest.TestCase):
    """Bugs met on real audits (pre-audits of 2026-12-17), anonymised."""

    def setUp(self):
        self.spec = json.loads(read(os.path.join(ROOT, "references", "example_spec.json")))
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "audit.xlsx")

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_active_tag_gives_totals_not_self_references(self):
        for t in self.spec["tags"]:
            t["status"] = "Inactive (paused)"
        build_audit_xlsx.build_workbook(self.spec, self.out)
        ws = openpyxl.load_workbook(self.out)["Summary"]
        for row in ws.iter_rows():
            for c in row:
                m = re.match(r"=SUM\(([A-Z])(\d+):[A-Z](\d+)\)", str(c.value or ""))
                if m:  # a total never covers its own row (SUM(B45:B44) gives #VALUE! once recalculated)
                    self.assertLessEqual(int(m.group(2)), int(m.group(3)), c.coordinate)
                    self.assertLess(int(m.group(3)), c.row, c.coordinate)

    def test_verdicts_on_the_scale_and_in_its_order(self):
        base = copy.deepcopy(self.spec)
        f = base["findings"][0]
        base["summary_findings"] = [{"finding": "a", "verdict": "to fix", "ref": 1},
                                    {"finding": "b", "verdict": "To decide*", "ref": 1},
                                    {"finding": "c", "verdict": "to confirm (observed)", "ref": 1}]
        build_audit_xlsx.build_workbook(base, self.out)       # case and suffixes accepted
        for bad, word in (("to check", "not on the scale"), ("OK", "order of the scale")):
            spec = copy.deepcopy(base)
            spec["summary_findings"].insert(0 if bad == "OK" else 1, {"finding": "x", "verdict": bad, "ref": 1})
            with self.assertRaises(ValueError) as ctx:
                build_audit_xlsx.build_workbook(spec, self.out)
            self.assertIn(word, str(ctx.exception))
        other = copy.deepcopy(base)                          # another language: its own six words
        other["verdict_scale"] = ["a corregir", "a decidir", "a vigilar", "a confirmar", "a excluir", "OK"]
        other["observed_label"] = "observado"
        for e, v in zip(other["summary_findings"], ("a corregir", "a decidir*", "a confirmar (observado)")):
            e["verdict"] = v
        build_audit_xlsx.build_workbook(other, self.out)
        self.assertTrue(f["title"])

    def test_would_be_fix_confirm_may_come_before_watch(self):
        """R20: SKILL.md step 7 puts a "to confirm" that would be "to fix" before "to watch"; the script accepts it,
        after the "to fix" rows only."""
        base = copy.deepcopy(self.spec)
        for order in (["to fix", "to confirm*", "to decide", "to watch", "to confirm"],
                      ["to fix", "to decide", "to confirm", "to watch"], ["to confirm", "to watch", "to confirm"]):
            spec = copy.deepcopy(base)
            spec["summary_findings"] = [{"finding": str(i), "verdict": v, "ref": 1} for i, v in enumerate(order)]
            build_audit_xlsx.build_workbook(spec, self.out)
        for order in (["to confirm", "to fix"], ["to watch", "to confirm", "to watch"], ["to decide", "to confirm", "to fix"]):
            spec = copy.deepcopy(base)
            spec["summary_findings"] = [{"finding": str(i), "verdict": v, "ref": 1} for i, v in enumerate(order)]
            with self.assertRaises(ValueError) as ctx:
                build_audit_xlsx.build_workbook(spec, self.out)
            self.assertIn("order of the scale", str(ctx.exception))

    def test_consent_key_parts_not_inside_other_words(self):
        import extract_container as ec
        for key in ("ldu", "dpo", "dpoCountry", "metaDpo", "ad_storage", "wait_for_update", "LDU"):
            self.assertTrue(ec.CONSENT_KEY_RE.search(key), key)
        for key in ("verticalThresholdUnits", "thresholdUnits", "holdUp", "endpoint"):
            self.assertFalse(ec.CONSENT_KEY_RE.search(key), key)

    def test_url_query_key_and_template_variable_settings(self):
        import extract_container as ec
        d = ec._gtm_macro_desc
        self.assertEqual(d({"function": "__u", "vtp_component": "QUERY", "vtp_queryKey": "p"}), "url.QUERY:p")
        self.assertEqual(d({"function": "__u", "vtp_component": "PATH"}), "url.PATH")
        self.assertEqual(d({"function": "__f", "vtp_component": "QUERY", "vtp_queryKey": "utm_source",
                            "vtp_enableMultiQueryKeys": True}), "referrer.QUERY:utm_source (several keys)")
        a = d({"function": "__cvt_7", "vtp_siteId": "111", "vtp_collectDomain": "collect.example-shop.com"})
        b = d({"function": "__cvt_7", "vtp_siteId": "222", "vtp_collectDomain": "collect.example-shop.com"})
        self.assertNotEqual(a, b)
        self.assertIn("siteId=111", a)
        macros = [{"function": "__cvt_7", "vtp_siteId": "111"}]
        self.assertEqual(ec._gtm_render(["macro", 0], macros), "{{template-variable cvt_7(siteId=111) [m0]}}")

    def test_csp_products_loaded_by_the_cmp_or_built_at_run_time(self):
        """Real pre-audits of 2026-12-17 (anonymised): GA4, Google Ads and Meta loaded by tarteaucitron services
        declared in a custom HTML tag; a Google tag whose ID is AW-{{constant}}; a script address built in the code;
        MTM custom HTML and alwaysUseSendBeacon."""
        import check_csp as c
        tac = {"id": "9", "type": "html", "params": {"html": "<script>tarteaucitron.user.gtagUa = 'G-XXXXXXXXXX';"
               "(tarteaucitron.job = tarteaucitron.job || []).push('gtag'); tarteaucitron.job.push('googleads');"
               "tarteaucitron.job.push('facebookpixel');</script>"}}
        ads = {"id": "4", "type": "googtag", "params": {"tagId": "AW-{{Constant - Ads ID}}"}}
        built = {"id": "5", "type": "html", "params": {"html": "<script>var s=document.createElement('script');"
                 "s.src = cfg.cdn + '/sdk.js';document.head.appendChild(s);</script>"}}
        products, _, notes = c.needs({"tags": [tac, ads, built]}, "fr")
        self.assertEqual(products["Google Analytics 4"]["tags"], ["9"])
        self.assertEqual(sorted(products["Google Ads"]["tags"]), ["4", "9"])
        text = json.dumps(notes)
        self.assertIn("'facebookpixel' loaded by tarteaucitron from tag 9", text)
        self.assertIn("tag 5", text)
        self.assertIn("only known at run time", text)
        mtm_html = {"id": "7", "type": "CustomHtml", "params": {"customHtml": {"joinedVariable": [
            "<script>var _paq = window._paq || []; _paq.push(['trackEvent','a','b']);</script>"]}}}
        mtm = {"platform": "Matomo Tag Manager", "tags": [mtm_html, {"id": "8", "type": "Matomo", "params": {
            "matomoConfig": {"matomoUrl": "https://analytics.example.org/", "alwaysUseSendBeacon": True},
            "html": "var u='//analytics.example.org/'; u+'matomo.php'"}}]}
        products, hosts, notes = c.needs(mtm, "")
        text = json.dumps(notes)
        self.assertIn("alwaysUseSendBeacon", text)
        self.assertIn("container_<ID>.js", text)
        self.assertEqual(c.inline_html_tags(mtm), ["7"])
        pols = c.read_policies("HTTP/2 200\ncontent-security-policy: script-src 'nonce-abc' https://analytics.example.org\n")
        res = c.check_page(self.page if hasattr(self, "page") else "https://www.example-shop.com/", pols, mtm, products, hosts)
        inline = [f for f in res["findings"] if f["what"].startswith("custom HTML")]
        self.assertTrue(inline and "Matomo Tag Manager inserts them" in inline[0]["detail"])

    def test_csp_page_not_read_and_endpoint_without_protocol(self):
        import check_csp as c
        self.assertIsNone(c.page_not_read("HTTP/2 301\nlocation: /fr\n\nHTTP/2 200\ncontent-type: text/html\n"))
        self.assertIn("bot protection", c.page_not_read("HTTP/2 403\nserver: cloudflare\ncf-mitigated: challenge\n"))
        self.assertIn("bot protection", c.page_not_read("HTTP/2 403\n", "<title>Attention Required! | Cloudflare</title>"))
        self.assertIn("HTTP 404", c.page_not_read("HTTP/1.1 404 Not Found\n"))
        view = {"tags": [], "server_side": [{"endpoint": "sgtm.example-shop.com", "hits": [{"tag_id": 3}]}]}
        products, _, notes = c.needs(view, "")
        self.assertIn("Server-side endpoint sgtm.example-shop.com", products)
        self.assertTrue(any("without protocol" in n["note"] for n in notes))
