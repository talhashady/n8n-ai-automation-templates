"""Generate the n8n workflow JSON files in workflows/. Run: python tools/build_workflows.py"""
import json
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "workflows"
NS = uuid.UUID("6f1c2d3e-4b5a-4c6d-8e7f-901234567890")


def nid(wf, name):
    return str(uuid.uuid5(NS, wf + "/" + name))


def node(wf, name, type_, version, pos, params, **extra):
    n = {"parameters": params, "id": nid(wf, name), "name": name, "type": f"n8n-nodes-base.{type_}",
         "typeVersion": version, "position": pos}
    n.update(extra)
    return n


def chain(*names, branch_map=None):
    """Connect nodes in order; branch_map {(from, output_index): to} adds IF/Switch branches."""
    conns = {}
    for a, b in zip(names, names[1:]):
        conns.setdefault(a, {"main": [[]]})["main"][0].append({"node": b, "type": "main", "index": 0})
    for (a, out), b in (branch_map or {}).items():
        m = conns.setdefault(a, {"main": [[]]})["main"]
        while len(m) <= out:
            m.append([])
        m[out].append({"node": b, "type": "main", "index": 0})
    return conns


def openai_request(wf, name, pos, system, user_expr, json_mode=False):
    body = ("={{ JSON.stringify({ model: 'gpt-4o-mini', temperature: 0.3, "
            + ("response_format: { type: 'json_object' }, " if json_mode else "")
            + f"messages: [ {{ role: 'system', content: {json.dumps(system)} }}, "
            + f"{{ role: 'user', content: {user_expr} }} ] }}) }}}}")
    return node(wf, name, "httpRequest", 4.2, pos, {
        "method": "POST", "url": "https://api.openai.com/v1/chat/completions",
        "authentication": "predefinedCredentialType", "nodeCredentialType": "openAiApi",
        "sendBody": True, "specifyBody": "json", "jsonBody": body, "options": {"timeout": 20000}},
        credentials={"openAiApi": {"id": "", "name": "OpenAI account"}}, retryOnFail=True, maxTries=2)


def sheet_ref():
    return {"documentId": {"__rl": True, "mode": "url", "value": "https://docs.google.com/spreadsheets/d/YOUR_SHEET_ID"},
            "sheetName": {"__rl": True, "mode": "name", "value": "Sheet1"}}


def sheets_append(wf, name, pos, sheet, columns: dict):
    p = sheet_ref(); p["sheetName"]["value"] = sheet
    return node(wf, name, "googleSheets", 4.5, pos, {
        "operation": "append", **p,
        "columns": {"mappingMode": "defineBelow", "value": columns, "matchingColumns": [], "schema": [
            {"id": k, "displayName": k, "required": False, "defaultMatch": False, "display": True,
             "type": "string", "canBeUsedToMatch": True} for k in columns]},
        "options": {}}, credentials={"googleSheetsOAuth2Api": {"id": "", "name": "Google Sheets account"}})


def twilio_sms(wf, name, pos, to_expr, msg_expr):
    return node(wf, name, "twilio", 1, pos, {"from": "+15550100000", "to": to_expr, "message": msg_expr, "options": {}},
                credentials={"twilioApi": {"id": "", "name": "Twilio account"}})


def sticky(wf, text, pos, w=420, h=260):
    return {"parameters": {"content": text, "height": h, "width": w}, "id": nid(wf, "note" + text[:10]),
            "name": "Note " + text[:12], "type": "n8n-nodes-base.stickyNote", "typeVersion": 1, "position": pos}


def workflow(name, nodes, connections, tags):
    return {"name": name, "nodes": nodes, "connections": connections, "active": False,
            "settings": {"executionOrder": "v1"}, "pinData": {}, "meta": {"templateCredsSetupCompleted": False},
            "tags": []}


def lead_capture():
    wf = "lead"
    nodes = [
        sticky(wf, "## Lead form → AI reply → Gmail → Sheet\nPOST JSON {name, email, phone, message} to the webhook "
                   "(website form, Typeform, Facebook Lead Ads via HTTP). An AI drafts a personal reply within a minute, "
                   "Gmail sends it, and the lead is logged.\n\nSet up: OpenAI, Gmail and Google Sheets credentials; "
                   "your sheet URL; edit the business details in the AI prompt.", [-80, -380], 520, 300),
        node(wf, "New lead", "webhook", 2, [0, 0], {"httpMethod": "POST", "path": "new-lead", "responseMode": "responseNode",
                                                     "options": {}}, webhookId=nid(wf, "hook")),
        node(wf, "Validate lead", "code", 2, [220, 0], {"jsCode": (
            "const b = $input.first().json.body || {};\n"
            "const email = String(b.email || '').trim().toLowerCase();\n"
            "if (!/^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(email)) {\n"
            "  throw new Error('Lead rejected: invalid email');\n}\n"
            "return [{ json: {\n  name: String(b.name || 'there').trim().slice(0, 80),\n  email,\n"
            "  phone: String(b.phone || '').trim(),\n  message: String(b.message || '').trim().slice(0, 2000),\n"
            "  received_at: new Date().toISOString(),\n} }];")}),
        openai_request(wf, "AI drafts reply", [440, 0],
                       "You write short, warm email replies for Bright Smile Dental. 3-4 sentences, plain text, no "
                       "prices or medical advice. Thank them, answer what you can from their message, and invite them "
                       "to book by replying or calling +1 555 010 0000. Sign off as 'The Bright Smile team'.",
                       "`Lead name: ${$json.name}\\nTheir message: ${$json.message}`"),
        node(wf, "Send reply", "gmail", 2.1, [660, 0], {
            "sendTo": "={{ $('Validate lead').item.json.email }}",
            "subject": "=Thanks for reaching out, {{ $('Validate lead').item.json.name }}!",
            "emailType": "text", "message": "={{ $json.choices[0].message.content }}",
            "options": {"appendAttribution": False}},
            credentials={"gmailOAuth2": {"id": "", "name": "Gmail account"}}),
        sheets_append(wf, "Log lead", [880, 0], "Leads", {
            "received_at": "={{ $('Validate lead').item.json.received_at }}",
            "name": "={{ $('Validate lead').item.json.name }}", "email": "={{ $('Validate lead').item.json.email }}",
            "phone": "={{ $('Validate lead').item.json.phone }}", "message": "={{ $('Validate lead').item.json.message }}",
            "ai_reply": "={{ $('AI drafts reply').item.json.choices[0].message.content }}", "status": "replied"}),
        node(wf, "Respond OK", "respondToWebhook", 1.1, [1100, 0], {"respondWith": "json",
             "responseBody": "={{ { ok: true } }}", "options": {}}),
    ]
    return workflow("Lead form → AI reply → Gmail → Google Sheets", nodes,
                    chain("New lead", "Validate lead", "AI drafts reply", "Send reply", "Log lead", "Respond OK"), [])


def missed_call():
    wf = "missed"
    cond = {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"}, "combinator": "or",
            "conditions": [{"id": nid(wf, s), "leftValue": "={{ $json.body.CallStatus }}", "rightValue": s,
                            "operator": {"type": "string", "operation": "equals"}} for s in ("no-answer", "busy", "failed")]}
    nodes = [
        sticky(wf, "## Missed call → instant SMS text-back\nSet this webhook as your Twilio number's *call status "
                   "callback*. When a call is missed, busy or failed, the caller gets a text within seconds and it's "
                   "logged, so no lead goes to voicemail and disappears.\n\nSet up: Twilio + Google Sheets credentials, "
                   "your Twilio number in 'Text the caller'.", [-80, -380], 520, 280),
        node(wf, "Twilio call status", "webhook", 2, [0, 0], {"httpMethod": "POST", "path": "call-status",
                                                              "responseMode": "onReceived", "options": {}},
             webhookId=nid(wf, "hook")),
        node(wf, "Was it missed?", "if", 2, [220, 0], {"conditions": cond, "options": {}}),
        twilio_sms(wf, "Text the caller", [460, -100], "={{ $json.body.From }}",
                   "Hi, this is Bright Smile Dental, sorry we missed your call! Reply here and we'll help you book, "
                   "or call back anytime. Reply STOP to opt out."),
        sheets_append(wf, "Log missed call", [700, -100], "Missed calls", {
            "time": "={{ $now.toISO() }}", "caller": "={{ $('Twilio call status').item.json.body.From }}",
            "status": "={{ $('Twilio call status').item.json.body.CallStatus }}", "texted": "yes"}),
    ]
    return workflow("Missed call → SMS text-back (Twilio)", nodes,
                    chain("Twilio call status", "Was it missed?", branch_map={("Was it missed?", 0): "Text the caller"})
                    | {"Text the caller": {"main": [[{"node": "Log missed call", "type": "main", "index": 0}]]}}, [])


def reminders():
    wf = "remind"
    p = sheet_ref(); p["sheetName"]["value"] = "Appointments"
    nodes = [
        sticky(wf, "## Daily appointment reminders by SMS\nEvery day at 6 PM, reads tomorrow's appointments from a "
                   "Google Sheet (columns: id, name, phone, date YYYY-MM-DD, time, reminded) and texts each patient once. "
                   "Marks the row so nobody gets two reminders.\n\nSet up: Google Sheets + Twilio credentials, sheet URL, "
                   "and your timezone in workflow settings.", [-80, -400], 520, 300),
        node(wf, "Every day 6 PM", "scheduleTrigger", 1.2, [0, 0], {"rule": {"interval": [{"field": "days", "triggerAtHour": 18}]}}),
        node(wf, "Read appointments", "googleSheets", 4.5, [220, 0], {"operation": "read", **p, "options": {}},
             credentials={"googleSheetsOAuth2Api": {"id": "", "name": "Google Sheets account"}}),
        node(wf, "Tomorrow, not reminded", "code", 2, [440, 0], {"jsCode": (
            "const tomorrow = $now.plus({ days: 1 }).toISODate();\n"
            "return $input.all().filter(i => String(i.json.date) === tomorrow\n"
            "  && String(i.json.reminded || '').toLowerCase() !== 'yes'\n  && String(i.json.phone || '').trim() !== '');")}),
        twilio_sms(wf, "Send reminder", [660, 0], "={{ $json.phone }}",
                   "=Hi {{ $json.name.split(' ')[0] }}, a reminder of your Bright Smile Dental appointment tomorrow at "
                   "{{ $json.time }}. Reply C to cancel or call +1 555 010 0000. Reply STOP to opt out."),
        node(wf, "Mark reminded", "googleSheets", 4.5, [880, 0], {"operation": "update", **p,
             "columns": {"mappingMode": "defineBelow", "matchingColumns": ["id"],
                         "value": {"id": "={{ $('Tomorrow, not reminded').item.json.id }}", "reminded": "yes"},
                         "schema": [{"id": c, "displayName": c, "required": False, "defaultMatch": c == "id",
                                     "display": True, "type": "string", "canBeUsedToMatch": True} for c in ("id", "reminded")]},
             "options": {}}, credentials={"googleSheetsOAuth2Api": {"id": "", "name": "Google Sheets account"}}),
    ]
    return workflow("Daily appointment reminders (Google Sheets → Twilio SMS)", nodes,
                    chain("Every day 6 PM", "Read appointments", "Tomorrow, not reminded", "Send reminder", "Mark reminded"), [])


def inbox_triage():
    wf = "triage"
    cond = {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"}, "combinator": "and",
            "conditions": [{"id": nid(wf, "urgent"), "leftValue": "={{ $json.urgent }}", "rightValue": "",
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}]}
    nodes = [
        sticky(wf, "## Gmail inbox triage with AI\nEvery new email is classified by AI (lead, support, invoice, "
                   "spam, other) with a one-line summary, logged to a sheet, and urgent ones trigger an SMS to the owner.\n\n"
                   "Set up: Gmail, OpenAI, Google Sheets, Twilio credentials; the owner's phone number in 'Alert owner'.",
               [-80, -400], 520, 280),
        node(wf, "New email", "gmailTrigger", 1.2, [0, 0], {"pollTimes": {"item": [{"mode": "everyMinute"}]},
             "simple": True, "filters": {"labelIds": ["INBOX"]}, "options": {}},
             credentials={"gmailOAuth2": {"id": "", "name": "Gmail account"}}),
        openai_request(wf, "AI classifies", [220, 0],
                       "Classify the email for a small business. Reply as JSON: {\"category\": one of "
                       "lead|support|invoice|spam|other, \"urgent\": true|false, \"summary\": one sentence}. "
                       "Urgent = a customer is waiting, upset, or money/deadline is at stake today.",
                       "`From: ${$json.From}\\nSubject: ${$json.Subject}\\n\\n${String($json.snippet || '').slice(0, 1500)}`",
                       json_mode=True),
        node(wf, "Parse result", "code", 2, [440, 0], {"jsCode": (
            "return $input.all().map((item, i) => {\n"
            "  const email = $('New email').itemMatching(i).json;\n  let r = {};\n"
            "  try { r = JSON.parse(item.json.choices[0].message.content); } catch (e) { r = {}; }\n"
            "  const allowed = ['lead', 'support', 'invoice', 'spam', 'other'];\n"
            "  return { json: {\n    id: email.id, from: email.From, subject: email.Subject,\n"
            "    category: allowed.includes(r.category) ? r.category : 'other',\n"
            "    urgent: r.urgent === true,\n    summary: String(r.summary || '').slice(0, 300),\n  } };\n});")}),
        sheets_append(wf, "Log email", [660, 0], "Inbox", {
            "time": "={{ $now.toISO() }}", "from": "={{ $json.from }}", "subject": "={{ $json.subject }}",
            "category": "={{ $json.category }}", "urgent": "={{ $json.urgent }}", "summary": "={{ $json.summary }}"}),
        node(wf, "Urgent?", "if", 2, [880, 0], {"conditions": {**cond, "conditions": [
            {**cond["conditions"][0], "leftValue": "={{ $('Parse result').item.json.urgent }}"}]}, "options": {}}),
        twilio_sms(wf, "Alert owner", [1100, -100], "+15550199999",
                   "=Urgent {{ $('Parse result').item.json.category }} email from {{ $('Parse result').item.json.from }}: "
                   "{{ $('Parse result').item.json.summary }}"),
    ]
    return workflow("Gmail inbox triage with AI → Sheet + urgent SMS alert", nodes,
                    chain("New email", "AI classifies", "Parse result", "Log email", "Urgent?",
                          branch_map={("Urgent?", 0): "Alert owner"}) | {}, [])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for slug, fn in [("01-lead-form-ai-reply", lead_capture), ("02-missed-call-text-back", missed_call),
                     ("03-appointment-reminders", reminders), ("04-gmail-ai-triage", inbox_triage)]:
        wf = fn()
        # fix chain(): the IF node's branch connection must not also be a straight-line connection
        (OUT / f"{slug}.json").write_text(json.dumps(wf, indent=2) + "\n")
        print("wrote", slug)
