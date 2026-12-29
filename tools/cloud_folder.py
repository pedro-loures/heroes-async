"""Read a user-selected shared game folder. No browser credentials or saved tokens."""
import base64,hashlib,json,os,re,secrets,sys,time,zipfile
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from urllib import request,error,parse

GRAPH='https://graph.microsoft.com/v1.0'
stage='Starting import'
class ImportFailure(ValueError):
    """Only fixed diagnostic labels and counters. Never include a URL or response."""

def redirect_target(uri,location,google,hop,status):
    prefix='Redirect %d HTTP %d '%(hop,status)
    if not location:raise ImportFailure(prefix+'missing Location')
    try:
        target=parse.urljoin(uri,location)
        u=parse.urlsplit(target)
        port=u.port
    except ValueError:
        raise ImportFailure(prefix+'malformed URL or port') from None
    if u.scheme!='https':raise ImportFailure(prefix+'requires HTTPS')
    if u.username is not None:raise ImportFailure(prefix+'contains user info')
    if port not in (443,None):raise ImportFailure(prefix+'unexpected port')
    hosts=('.googleusercontent.com','.googleapis.com') if google else ('.files.1drv.com','.1drv.com','.sharepoint.com','.storage.live.com','.microsoftpersonalcontent.com')
    if not (u.hostname or '').endswith(hosts):
        # Classify known provider domains without logging tenant or signed link details.
        domains=('onedrive.com','1drv.ms','sharepointonline.com','sharepoint.com','live.com',
                 'microsoft.com','microsoftpersonalcontent.com','windows.net','office.com','google.com')
        domain=next((s for s in domains if u.hostname==s or (u.hostname or '').endswith('.'+s)),'other')
        raise ImportFailure(prefix+'host blocked '+domain)
    return target
def mark(label):
    global stage
    stage=label
    print('STATUS '+stage,flush=True)
DRIVE='https://www.googleapis.com/drive/v3/files'
MS='https://login.microsoftonline.com/consumers/oauth2/v2.0/'
# Public native application identifier. This client uses PKCE without a secret.
MS_CLIENT_ID='069e07e1-ff87-4847-9c60-a408f28581db'
AUTH={'Google':('https://accounts.google.com/o/oauth2/v2/auth','https://oauth2.googleapis.com/token','https://www.googleapis.com/auth/drive.readonly'),
      'Microsoft':(MS+'authorize',MS+'token','https://graph.microsoft.com/Files.Read')}

# Only emit fixed labels. The scope field and the remainder of the token
# response are untrusted. Keep the failure stage intact for the setup UI.
SCOPE_NAMES={name.casefold():name for name in (
    'Files.Read','Files.Read.All','Files.ReadWrite','Files.ReadWrite.All',
    'Files.Read.Selected','Files.ReadWrite.Selected','Files.ReadWrite.AppFolder',
    'Files.SelectedOperations.Selected','Files.ReadWrite.CreatedByApp',
    'Sites.Read.All','Sites.ReadWrite.All','Sites.Selected',
    'User.Read','User.ReadWrite','User.ReadBasic.All','User.Read.All',
    'openid','profile','email','offline_access','OneDrive.ReadOnly',
    'OneDrive.ReadWrite','wl.basic','wl.signin','wl.offline_access',
    'wl.skydrive','wl.skydrive_update')}

def log_microsoft_scopes(scopes):
    if not isinstance(scopes,str) or not scopes.strip():
        print('STATUS Microsoft scopes missing or empty',flush=True)
        return
    values=scopes.split()
    unknown=0
    for value in values:
        key=value.casefold()
        form='bare'
        for prefix,label in (('https://graph.microsoft.com/','Graph URL'),
                             ('00000003-0000-0000-c000-000000000000/','Graph ID')):
            if key.startswith(prefix):
                key=key[len(prefix):]
                form=label
                break
        if key in SCOPE_NAMES:
            print('STATUS Microsoft scope',SCOPE_NAMES[key],form,flush=True)
        else:unknown+=1
    print('STATUS Microsoft scopes total',len(values),'unknown',unknown,flush=True)

def microsoft_token(response):
    scopes=response.get('scope')
    log_microsoft_scopes(scopes)
    if not isinstance(scopes,str) or not scopes.strip():
        raise ImportFailure('Missing scope')
    if scopes.strip().casefold() not in ('files.read',AUTH['Microsoft'][2].casefold()):
        raise ImportFailure('Unexpected scope')
    token=response['access_token']
    if not isinstance(token,str) or not token:raise ImportFailure('Missing token')
    mark('Microsoft Files.Read confirmed')
    return token
def b64(data):return base64.urlsafe_b64encode(data).decode().rstrip('=')
def esc(value):return parse.quote(value,safe='')
def ident(value):
    if not re.fullmatch('[a-zA-Z0-9_-]+',value):raise ValueError('Invalid item ID')
    return value

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
opener=request.build_opener(NoRedirect)
def read_json(req):
    with opener.open(req,timeout=35) as f:
        data=f.read(8388609)
        if len(data)>8388608:raise ValueError('Large listing')
        return json.loads(data)
def login(provider):
    client=MS_CLIENT_ID if provider=='Microsoft' else os.environ['HEROES_GOOGLE_CLIENT_ID']
    verifier,state=secrets.token_urlsafe(48),secrets.token_urlsafe(32)
    endpoint,token,scope=AUTH[provider]
    result={}
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def setup(self):
            super().setup()
            self.connection.settimeout(4)
        def do_GET(self):
            url=parse.urlsplit(self.path)
            args=parse.parse_qs(url.query)
            if url.path!='/' or args.get('state')!=[state] or self.headers.get('Host')!=host:
                self.send_error(400);return
            result.update(args)
            self.send_response(200)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Type','text/plain')
            self.end_headers()
            self.wfile.write(b'Return to Heroes Async Setup. You may close this tab.')
    with HTTPServer(('127.0.0.1',0),Callback) as server:
        host=('localhost' if provider=='Microsoft' else '127.0.0.1')+':'+str(server.server_port)
        redirect='http://'+host+'/'
        params=dict(client_id=client,redirect_uri=redirect,response_type='code',scope=scope,state=state,
                    code_challenge_method='S256',code_challenge=b64(hashlib.sha256(verifier.encode()).digest()))
        mark('Opening sign-in')
        os.startfile(endpoint+'?'+parse.urlencode(params))
        mark('Waiting for sign-in')
        server.timeout=1
        end=time.monotonic()+240
        while time.monotonic()<end and not result:server.handle_request()
    if not result:raise TimeoutError()
    if 'error' in result or len(result.get('code',[]))!=1:raise PermissionError()
    mark('Exchanging sign-in code')
    fields=dict(code=result['code'][0],client_id=client,redirect_uri=redirect,grant_type='authorization_code',code_verifier=verifier)
    if provider=='Google':fields['client_secret']=os.environ['HEROES_GOOGLE_CLIENT_SECRET']
    else:fields['scope']=scope
    response=read_json(request.Request(token,parse.urlencode(fields).encode()))
    if provider=='Microsoft':
        mark('Checking Microsoft permission')
        return microsoft_token(response)
    return response['access_token']

class Folder:
    def __init__(self,link,authorized):
        url=parse.urlsplit(link)
        if url.scheme!='https' or url.username is not None or url.port not in (None,443):raise ValueError()
        host=url.hostname or ''
        self.google=host=='drive.google.com'
        if not self.google and host not in ('1drv.ms','onedrive.live.com') and not host.endswith('.sharepoint.com'):raise ValueError()
        self.headers={}
        if authorized:self.headers['Authorization']='Bearer '+login('Google' if self.google else 'Microsoft')
        elif self.google:self.headers['X-Goog-Api-Key']=os.environ['HEROES_GOOGLE_API_KEY']
        else:raise PermissionError()
        if self.google:
            query=parse.parse_qs(url.query)
            match=re.search(r'/folders/([\w-]+)',url.path)
            self.root=dict(id=ident(match[1] if match else query['id'][0]),resourceKey=query.get('resourcekey',[''])[0])
        else:
            uri=GRAPH+'/shares/u!'+b64(link.encode())+'/driveItem'
            mark('Resolving OneDrive share')
            self.root=read_json(request.Request(uri,headers=self.headers))
            if 'folder' not in self.root:raise ValueError()
            mark('OneDrive folder resolved')
    def msitem(self,item):
        return GRAPH+'/drives/'+esc(item['parentReference']['driveId'])+'/items/'+esc(item['id'])
    def headers_for(self,item):
        headers=self.headers.copy()
        if self.google and item.get('resourceKey'):
            headers['X-Goog-Drive-Resource-Keys']=ident(item['id'])+'/'+ident(item['resourceKey'])
        return headers
    def children(self,parent):
        mark('Listing folder')
        page=''
        for _ in range(30):
            if self.google:
                args=dict(q="'"+ident(parent['id'])+"' in parents and trashed=false",pageSize=200,
                    fields='nextPageToken,files(id,name,size,mimeType,resourceKey)',supportsAllDrives='true',includeItemsFromAllDrives='true')
                if page:args['pageToken']=page
                uri=DRIVE+'?'+parse.urlencode(args)
            else:
                uri=page or self.msitem(parent)+'/children?$top=200'
                if not uri.startswith(GRAPH+'/'):raise ValueError()
            data=read_json(request.Request(uri,headers=self.headers_for(parent)))
            for item in data['files' if self.google else 'value']:
                if 'remoteItem' in item or item.get('mimeType')=='application/vnd.google-apps.shortcut':continue
                item['directory']='folder' in item or item.get('mimeType')=='application/vnd.google-apps.folder'
                yield item
            page=data.get('nextPageToken' if self.google else '@odata.nextLink')
            if not page:return
        raise ValueError('Listing limit')
    def download(self,item):
        uri=(DRIVE+'/'+ident(item['id'])+'?alt=media&supportsAllDrives=true' if self.google else self.msitem(item)+'/content')
        headers=self.headers_for(item)
        for hop in range(1,7):
            try:return opener.open(request.Request(uri,headers=headers),timeout=60)
            except error.HTTPError as e:
                if e.code not in (301,302,303,307,308):raise
                location=e.headers.get('Location')
                e.close()
                uri=redirect_target(uri,location,self.google,hop,e.code)
                headers={}
        raise ImportFailure('Redirect limit reached after 6 hops')

def game_root(folder):
    pending=[(folder.root,0)]
    for _ in range(24):
        if not pending:break
        parent,depth=pending.pop(0)
        dirs=[i for i in folder.children(parent) if i['directory']]
        names={d['name'].casefold():d for d in dirs}
        if 'data' in names and 'maps' in names:return names
        if depth<2:
            for d in dirs:
                name=d['name'].casefold()
                if name=='game' or 'heroes' in name or len(dirs)==1:pending.append((d,depth+1))
    raise FileNotFoundError()

def collect(folder,base,target):
    root=game_root(folder)
    mark('Loading game manifest')
    files=json.loads((base/'content.json').read_text())
    plan=[]
    groups=[('Data',files),('Maps',{})]
    music=base/'platform_app/music.json'
    if 'mp3' in root and music.is_file():
        groups.append(('Mp3',json.loads(music.read_text())))
    for directory,expected in groups:
        if directory=='Maps':
            # Local import only. Never trust a provider path as a ZIP member name.
            pending=[root['maps']]
            seen=set()
            number=0
            pilots={(m['name']+'.h3m').casefold():m['name']+'.h3m'
                    for m in json.loads((base/'cloud/maps.json').read_text())}
            while pending:
                parent=pending.pop()
                if parent['id'] in seen:continue
                seen.add(parent['id'])
                for item in folder.children(parent):
                    if item['directory']:
                        pending.append(item)
                        continue
                    name=item['name'].casefold()
                    if not name.endswith(('.h3m','.vmap','.h3c','.h3t')):continue
                    number+=1
                    suffix=name.rsplit('.',1)[1]
                    member=pilots.pop(name,None) or f'import-{number}.{suffix}'
                    plan.append(('Maps/'+member,item,None))
            if not number:raise FileNotFoundError()
            continue
        entries={}
        for f in folder.children(root[directory.lower()]):
            name=f['name'].casefold()
            if f['directory']:continue
            entries[name]=None if name in entries else f
        mark('Checking required '+directory+' files')
        for name,digest in expected.items():
            item=entries.get(name.casefold())
            if not item:
                if directory=='Mp3':continue
                raise FileNotFoundError()
            plan.append((directory+'/'+name,item,digest))
    sizes=[int(item.get('size') or -1) for _,item,_ in plan]
    expected_bytes=sum(sizes) if min(sizes)>0 else -1
    completed=0
    with zipfile.ZipFile(target,'x',allowZip64=True) as archive:
        for i,(name,item,digest) in enumerate(plan,1):
            mark('Downloading file %d'%i)
            def report(count):
                print(f'BYTES|{completed+count}|{expected_bytes}|{i}|{len(plan)}|{count}|{sizes[i-1]}|{name}',flush=True)
            report(0)
            last=time.monotonic()
            check=hashlib.sha256()
            total=0
            with folder.download(item) as stream,archive.open(name,'w') as dest:
                while block:=stream.read(262144):
                    total+=len(block)
                    limit=768 if name.startswith('Data/') else 16
                    if total>limit*1024**2:raise ImportFailure('File exceeds %d MiB limit'%limit)
                    check.update(block)
                    dest.write(block)
                    if time.monotonic()-last>=.2:
                        report(total)
                        last=time.monotonic()
            if total!=sizes[i-1]:expected_bytes=-1
            report(total)
            completed+=total
            if check.hexdigest()!=digest and name.startswith('Data/'):
                mark('Game file %d checksum mismatch'%i)
                raise FileNotFoundError()
    mark('Import archive ready')

def diagnostic(exc):
    reason=type(exc).__name__
    if isinstance(exc,ImportFailure):reason=str(exc)
    elif isinstance(exc,ValueError):
        tb=exc.__traceback__
        while tb:
            if tb.tb_frame.f_code.co_filename==__file__:reason='ValueError at importer line %d'%tb.tb_lineno
            tb=tb.tb_next
    if isinstance(exc,error.HTTPError):
        reason='HTTP %d'%exc.code
        try:
            body=json.loads(exc.read(32768))
            code=body.get('error')
            if isinstance(code,dict):code=code.get('code')
            if code in ('invalid_scope','invalid_grant','invalid_client','invalid_request','accessDenied','itemNotFound','InvalidAuthenticationToken','invalidRequest','notAllowed','throttledRequest'):
                reason+=' '+code
            number=re.search(r'AADSTS[0-9]{4,10}',str(body.get('error_description','')))
            if number:reason+=' '+number.group()
        except Exception:pass
    return stage+' - '+reason

if __name__=='__main__':
    try:
        link=base64.b64decode(sys.stdin.readline().strip()).decode()
        collect(Folder(link,sys.argv[1]=='login'),Path.cwd(),Path(sys.argv[2]))
    except Exception as exc:
        print('STATUS '+diagnostic(exc),flush=True)
        sys.exit(3 if isinstance(exc,FileNotFoundError) and stage not in ('Opening sign-in','Loading game manifest') else 2)
