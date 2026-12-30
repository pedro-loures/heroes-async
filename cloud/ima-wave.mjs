/** Decode 4-bit Microsoft IMA WAV in memory when Web Audio lacks this codec. */
export const imaScript=String.raw`function decodeImaWave(context,bytes){
  const wave=new DataView(bytes)
  const u16=i=>wave.getUint16(i,true),u32=i=>wave.getUint32(i,true)
  if(wave.byteLength<12||wave.getUint32(0)!==0x52494646||wave.getUint32(8)!==0x57415645)throw Error()
  let format,start,size,frames
  for(let i=12;i+8<=wave.byteLength;){
    const tag=wave.getUint32(i),length=u32(i+4),body=i+8
    if(body+length>wave.byteLength)throw Error()
    if(tag===0x666d7420&&length>=20)format=body
    if(tag===0x66616374&&length>=4)frames=u32(body)
    if(tag===0x64617461){start=body;size=length}
    i=body+length+(length&1)
  }
  if(!format||!size||u16(format)!==17||u16(format+14)!==4)throw Error()
  const channels=u16(format+2),rate=u32(format+4),block=u16(format+12),samples=u16(format+18)
  const header=4*channels
  if(![1,2].includes(channels)||rate<8000||rate>96000||block<=header||block%header||
     samples!==1+2*(block-header)/channels)throw Error()
  const tail=size%block
  const capacity=Math.floor(size/block)*samples+(tail>=header?1+Math.floor((tail-header)/header)*8:0)
  // Some archives end in a partial interleaved group. Only use complete channel groups.
  const length=Math.min(frames||capacity,capacity)
  if(!length||length>rate*30)throw Error()
  const output=context.createBuffer(channels,length,rate)
  const steps=[7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,
    107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,
    963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,
    5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,
    24623,27086,29794,32767]
  const adjust=[-1,-1,-1,-1,2,4,6,8]
  for(let channel=0;channel<channels;channel++){
    const pcm=output.getChannelData(channel)
    let frame=0
    for(let pos=start;frame<length;pos+=block){
      const base=pos+4*channel
      let value=wave.getInt16(base,true),index=wave.getUint8(base+2)
      if(index>88)throw Error()
      pcm[frame++]=value/32768
      const end=Math.min(pos+block,start+size)
      for(let group=pos+header;group+header<=end&&frame<length;group+=header){
        const word=u32(group+4*channel)
        for(let shift=0;shift<32&&frame<length;shift+=4){
          const code=word>>>shift&15,step=steps[index]
          let delta=step>>3
          if(code&4)delta+=step
          if(code&2)delta+=step>>1
          if(code&1)delta+=step>>2
          value=Math.max(-32768,Math.min(32767,value+(code&8?-delta:delta)))
          index=Math.max(0,Math.min(88,index+adjust[code&7]))
          pcm[frame++]=value/32768
        }
      }
    }
  }
  return output
}
`
