import {createHash} from 'node:crypto'

const prefix = '/windows-updates/'
const browserPrefix = '/web'+prefix
const headers = {'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}
const deny = status => new Response(null,{status,headers})
export const updateRoute = path => path.startsWith(prefix) || path.startsWith(browserPrefix)

export async function windowsUpdate(req,env) {
  try {
    const url = new URL(req.url)
    const browser = url.pathname.startsWith(browserPrefix)
    const token = browser
      ? req.headers.get('Cookie')?.match(/(?:^|;\s*)__Host-ha_session=([a-f0-9]{64})(?:;|$)/)?.[1]
      : req.headers.get('Authorization')?.match(/^Bearer ([a-f0-9]{64})$/)?.[1]
    if (!token) return deny(401)
    const account = await env.DB.prepare('SELECT player FROM identities WHERE token_hash=? AND expires>unixepoch()')
      .bind(createHash('sha256').update(token).digest('hex')).first()
    if (!account) return deny(403)
    if (req.method!=='GET') return deny(405)
    const digest = env.WINDOWS_UPDATE_SHA256
    if (typeof digest!=='string' || !/^[a-f0-9]{64}$/.test(digest)) return deny(503)
    const names = new Map([
      ['catalog.json','application/json'],
      ['catalog.sig','application/octet-stream'],
      ['app-'+digest+'.zip','application/zip']
    ])
    const name = url.pathname.slice((browser?browserPrefix:prefix).length)
    if (!names.has(name) || url.search || url.hash) return deny(404)
    const asset = await env.ASSETS.fetch(new URL('/'+name,url.origin).href)
    if (asset.status!==200) return deny(503)
    return new Response(asset.body,{headers:{...headers,'Content-Type':names.get(name),
      'Content-Disposition':'attachment; filename="'+name+'"'}})
  } catch {
    return deny(503)
  }
}
