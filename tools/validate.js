const path=require("path"), fs=require("fs");
const {NodeHelpers}=require("n8n-workflow");
const {commonPollingParameters}=require("n8n-core/dist/nodes-loader/constants.js");
const B=path.join(path.dirname(require.resolve("n8n-nodes-base/package.json")),"dist/nodes");
const files={webhook:"Webhook/Webhook.node.js",httpRequest:"HttpRequest/HttpRequest.node.js",googleSheets:"Google/Sheet/GoogleSheets.node.js",
 gmail:"Google/Gmail/Gmail.node.js",gmailTrigger:"Google/Gmail/GmailTrigger.node.js",twilio:"Twilio/Twilio.node.js",if:"If/If.node.js",
 code:"Code/Code.node.js",scheduleTrigger:"Schedule/ScheduleTrigger.node.js",respondToWebhook:"RespondToWebhook/RespondToWebhook.node.js",stickyNote:"StickyNote/StickyNote.node.js"};
function desc(type,ver){ const t=type.replace("n8n-nodes-base.",""); const m=require(path.resolve(B,files[t])); const C=Object.values(m)[0]; const n=new C();
 let d; if(n.nodeVersions){ const k=Object.keys(n.nodeVersions).find(x=>Number(x)===Number(ver)); if(!k) throw new Error("no version "+ver+" for "+t); d=n.nodeVersions[k].description;} 
 else { if(!([].concat(n.description.version)).includes(ver)) throw new Error("bad version "+ver+" for "+t); d=n.description; }
 // n8n's loader prepends pollTimes to every polling trigger
 if(d.polling && !d.properties.some(p=>p.name==="pollTimes")) d={...d,properties:[...commonPollingParameters,...d.properties]};
 return d; }
let bad=0;
for(const f of process.argv.slice(2)){ const wf=JSON.parse(fs.readFileSync(f)); console.log("==",path.basename(f));
 for(const node of wf.nodes){ const d=desc(node.type,node.typeVersion);
   const full=NodeHelpers.getNodeParameters(d.properties,node.parameters,true,false,node,d);
   const unknown=Object.keys(node.parameters).filter(k=>!d.properties.some(p=>p.name===k));
   const issues=NodeHelpers.getNodeParametersIssues(d.properties,{...node,parameters:full},d);
   const msg=[]; if(unknown.length) msg.push("UNKNOWN params: "+unknown.join(","));
   if(issues&&issues.parameters) msg.push("ISSUES: "+JSON.stringify(issues.parameters));
   if(msg.length){bad++; console.log("  ✗",node.name,msg.join(" | "));} else console.log("  ✓",node.name);
 }}
process.exit(bad?1:0);
