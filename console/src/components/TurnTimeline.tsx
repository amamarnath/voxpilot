import type {Turn} from "../api/types";
export function TurnTimeline({turns}:{turns:Turn[]}){
 return <section><h3>Redacted decision timeline</h3>{!turns.length?<p className="muted">No turns yet.</p>:<ol className="timeline">{turns.map(t=><li key={t.version}><span className="step">{t.version}</span><div><strong>{t.code.replaceAll("_"," ")}</strong><small>{t.language.toUpperCase()} · Proposed {t.pending||"none"} · Confirmed {t.booking||"none"}</small></div></li>)}</ol>}</section>;
}
