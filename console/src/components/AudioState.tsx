export function AudioState({paused}:{paused:boolean}){
 return <div className="audio-state"><span className={paused?"dot amber":"dot gray"}/><div><strong>{paused?"Staff review active":"Voice timing not measured"}</strong><small>{paused?"Automated changes paused":"No live microphone session is tracked in this console"}</small></div></div>;
}
