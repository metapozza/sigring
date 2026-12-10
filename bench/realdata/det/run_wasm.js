const fs=require('fs');
const [file,d,n,W,T]=process.argv.slice(2);
(async()=>{
  const {instance}=await WebAssembly.instantiate(fs.readFileSync(__dirname+'/det_real.wasm'),{env:{}});
  const e=instance.exports; const data=fs.readFileSync(file);
  const tt=Math.min(+T, data.length/8/(+d));
  new Uint8Array(e.memory.buffer, e.inbuf(), tt*(+d)*8).set(data.subarray(0, tt*(+d)*8));
  e.go(tt,+d,+n,+W);
  const h=x=>BigInt.asUintN(64,x).toString(16).padStart(16,'0');
  console.log(`${tt} ${d} ${n} ${W} int=${h(e.hint())} dbl=${h(e.hdbl())}`);
})();
