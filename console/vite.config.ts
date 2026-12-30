import { defineConfig } from "vite";
const target = "http://127.0.0.1:8012";
const local = "http://127.0.0.1:5179";
const options = {target, changeOrigin:true, ws:true, configure(proxy:any){
  proxy.on("proxyReq",(p:any,r:any)=>{
    // Accept browser writes only from this loopback console; other origins stay rejected.
    if(r.headers.origin===local)p.setHeader("Origin",target);
  });
}};
export default defineConfig({server:{host:"127.0.0.1",port:5179,strictPort:true,proxy:{"/v1":options,"/health":options,"/ready":options,"/metrics":options}}});
