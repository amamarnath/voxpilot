const labels:Record<string,string>={fri10:"Fri · 8 Jan · 10 AM",fri15:"Fri · 8 Jan · 3 PM",sat10:"Sat · 9 Jan · 10 AM",sat15:"Sat · 9 Jan · 3 PM",cancel:"Cancellation requested"};
function display(value:string){if(labels[value])return labels[value];const m=value.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})~([a-z]+)$/);return m?m[1]+" · "+m[2]+" IST · "+m[3]:value;}
export function BookingCard({pending,booking}:{pending:string|null;booking:string|null}){
 return <div className="booking-grid"><div className="booking proposed"><span>PROPOSED</span><strong>{pending?display(pending):"No proposal"}</strong><small>Awaiting fresh confirmation</small></div><div className="booking confirmed"><span>CONFIRMED</span><strong>{booking?display(booking):"No reservation"}</strong><small>Authoritative database result</small></div></div>;
}
