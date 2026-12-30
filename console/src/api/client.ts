import type {Call,Detail,Ticket,Metrics} from "./types";
export class ApiError extends Error{constructor(public status:number,msg:string){super(msg);}}
async function request<T>(path:string,options:RequestInit={}):Promise<T>{
  const res=await fetch(path,{credentials:"same-origin",...options,headers:{"Content-Type":"application/json",...options.headers}});
  const data=await res.json();
  if(!res.ok)throw new ApiError(res.status,data.error?.message||"Request failed.");
  return data as T;
}
export const api={
  mode:()=>request<{auth_mode:string;schedule_mode:string}>("/v1/site-mode"),
  logout:()=>request<{ok:boolean}>("/v1/operator/logout",{method:"POST",body:"{}"}),
  login:(alias:string,access_code:string)=>request<{identity:string}>("/v1/operator/login",{method:"POST",body:JSON.stringify({alias,access_code})}),
  calls:(signal?:AbortSignal)=>request<{items:Call[]}>("/v1/operator/calls",{signal}),
  detail:(id:string,signal?:AbortSignal)=>request<Detail>("/v1/operator/calls/"+id,{signal}),
  tickets:(signal?:AbortSignal)=>request<{items:Ticket[]}>("/v1/tickets",{signal}),
  metrics:(signal?:AbortSignal)=>request<Metrics>("/v1/metrics",{signal}),
  transition:(ticket:Ticket,action:"claim"|"release")=>request<Ticket>(`/v1/tickets/${ticket.id}/${action}`,{method:"POST",body:JSON.stringify({version:ticket.version})})
};
