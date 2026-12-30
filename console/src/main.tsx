/// <reference types="vite/client" />
import React,{useState,useEffect,useCallback} from "react";
import {createRoot} from "react-dom/client";
import {api,ApiError} from "./api/client";
import type {Call,Detail,Ticket,Metrics} from "./api/types";
import {Calls} from "./pages/Calls";
import {CallDetail} from "./pages/CallDetail";
import {HandoffPanel} from "./components/HandoffPanel";
import {Quality} from "./pages/Quality";
import "./theme.css";

const customerUrl=location.port==="5179"&&import.meta.env.DEV?"http://127.0.0.1:8012/audio-demo":"/audio-demo";
function App(){
 const [authMode,setAuthMode]=useState("demo");
 const [me,setMe]=useState(""),[alias,setAlias]=useState("operator-a"),[code,setCode]=useState(""),[loginError,setLoginError]=useState("");
 const [calls,setCalls]=useState<Call[]>([]),[tickets,setTickets]=useState<Ticket[]>([]),[metrics,setMetrics]=useState<Metrics|null>(null);
 const [selected,setSelected]=useState<string|null>(null),[detail,setDetail]=useState<Detail|null>(null),[page,setPage]=useState<"calls"|"quality">("calls");
 const [message,setMessage]=useState(""),[connected,setConnected]=useState(false),[busy,setBusy]=useState(false);
 const refresh=useCallback(async(signal?:AbortSignal)=>{
  try{const [a,b,m]=await Promise.all([api.calls(signal),api.tickets(signal),api.metrics(signal)]);setCalls(a.items);setTickets(b.items);setMetrics(m);setConnected(true);
      if(selected)setDetail(await api.detail(selected,signal));}
  catch(e){if(signal?.aborted)return;setConnected(false);if(e instanceof ApiError&&e.status===401){setMe("");setLoginError("Your demo session ended. Sign in again.");}else setMessage("Connection unavailable. Retrying local API.");}
 },[selected]);
 useEffect(()=>{void api.mode().then(m=>{setAuthMode(m.auth_mode);if(m.auth_mode==="managed")setAlias("");}).catch(()=>{});},[]);
 useEffect(()=>{if(!me)return;const controller=new AbortController();void refresh(controller.signal);const id=window.setInterval(()=>void refresh(controller.signal),3000);return()=>{controller.abort();window.clearInterval(id);};},[me,refresh]);
 async function login(e:React.FormEvent){
  e.preventDefault();setBusy(true);setLoginError("");
  try{const x=await api.login(alias,code);setMe(x.identity);setCode("");}
  catch(e){setLoginError(e instanceof Error?e.message:"Login failed.");}finally{setBusy(false);}
 }
 async function action(t:Ticket,a:"claim"|"release"){setBusy(true);setMessage("");try{await api.transition(t,a);setMessage(a==="claim"?"Ticket claimed. Automated changes remain paused.":"Ticket released.");await refresh();}catch(e){setMessage(e instanceof Error?e.message:"Action failed.");await refresh();}finally{setBusy(false);}}
 if(!me)return <main className="login"><section className="login-card"><div className="logo">VP</div><p className="eyebrow">ENGINEERING DEMO · LOCAL ONLY</p><h1>VoxPilot</h1><p>Multilingual voice reception, with verified booking states and human review.</p><form onSubmit={login}><label>{authMode==="managed"?"Operator account":"Fictional operator"}<input value={alias} onChange={e=>setAlias(e.target.value)} autoComplete="off" required/></label><label>{authMode==="managed"?"Password":"Demo access code"}<input type="password" value={code} onChange={e=>setCode(e.target.value)} autoComplete="off" required/></label><button className="primary" disabled={busy}>Enter operator console</button></form><p className="muted">{authMode==="managed"?"Use your locally provisioned operator account.":"Try operator-a / demo-ops-1357. No real account data."}</p><p role="alert">{loginError}</p><p><a className="customer-link" href={customerUrl}>Looking to talk to VoxPilot? Open customer voice assistant →</a></p></section></main>;
 const active=calls.find(c=>c.call_id===selected)||null;
 return <div className="layout"><aside><div className="brand"><span className="logo">VP</span><div><strong>VoxPilot</strong><small>OPERATIONS</small></div></div><nav><button className={page==="calls"?"nav active":"nav"} onClick={()=>setPage("calls")}>◉ Calls & review</button><button className={page==="quality"?"nav active":"nav"} onClick={()=>setPage("quality")}>▥ Quality metrics</button><a className="nav customer-link" href={customerUrl}>Customer voice assistant ↗</a></nav><div className="sidebar-bottom"><span className="dot green"/> Synthetic workspace<br/><small>Local demo · no real calls</small></div></aside><main><header><div><p className="eyebrow">VOICE AGENT CONTROL CENTER</p><h1>{page==="calls"?"Operations overview":"Quality & evidence"}</h1></div><div className="header-right"><span className={"badge "+(connected?"green":"amber")}>{connected?"Local API online":"Connecting"}</span><span>{me}</span><button onClick={async()=>{try{await api.logout();setMe("");setSelected(null);setCalls([]);setTickets([]);}catch{setMessage("Sign-out request failed. Try again.");}}}>Leave console</button></div></header>
 <div className="summary"><article><span>Verified demo calls</span><strong>{calls.length}</strong><small>Scoped fictional users</small></article><article><span>Confirmed slots</span><strong>{calls.filter(c=>c.booking).length}</strong><small>Database authority</small></article><article><span>Review queue</span><strong>{tickets.filter(t=>t.state==="queued").length}</strong><small>Awaiting staff claim</small></article></div>
 {message&&<p role="status" className="notice">{message}</p>}
 {page==="calls"?<><div className="two-col"><Calls items={calls} selected={selected} onSelect={setSelected}/><CallDetail call={active} detail={detail}/></div><HandoffPanel tickets={tickets} me={me} onAction={action} busy={busy}/></>:<Quality metrics={metrics}/>}
 <footer>VoxPilot · Local portfolio prototype · Metrics distinguish simulations from live inference.</footer></main></div>;
}
createRoot(document.getElementById("root")!).render(<App/>);
