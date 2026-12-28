// Private D1 pilot adapter. The existing revision row controls visibility.
export function parts(db){
  return {
    async put(id,data){
      const writes=[]
      for(let pos=0;pos<data.length;pos+=524288)
        writes.push(db.prepare('INSERT INTO save_parts VALUES(?,?,?)').bind(id,pos,new Uint8Array(data.subarray(pos,pos+524288)).buffer))
      await db.batch(writes)
    },
    async get(id){
      const rows=await db.prepare('SELECT payload FROM save_parts WHERE object_key=? ORDER BY offset_bytes').bind(id).raw()
      if(!rows.length)return null
      return new Response(new Blob(rows.map(([v])=>new Uint8Array(v))))
    },
    async delete(id){await db.prepare('DELETE FROM save_parts WHERE object_key=?').bind(id).run()}
  }
}
