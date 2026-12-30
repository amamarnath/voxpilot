import type {Call,Detail} from "../api/types";
import {BookingCard} from "../components/BookingCard";
import {AudioState} from "../components/AudioState";
import {TurnTimeline} from "../components/TurnTimeline";
export function CallDetail({call,detail}:{call:Call|null;detail:Detail|null}){
 return <section className="panel" data-testid="call-detail"><h2>Call detail</h2>{!call?<div className="empty">Select a call to inspect its decisions.</div>:<><div className="detail-header"><strong>{call.customer}</strong><span className="badge neutral">{call.code.replaceAll("_"," ")}</span></div><AudioState paused={call.paused}/><BookingCard pending={call.pending} booking={call.booking}/><TurnTimeline turns={detail?.call_id===call.call_id?detail.timeline:[]}/></>}</section>;
}
