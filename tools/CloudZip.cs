using System;
using System.IO;
using System.IO.Compression;
using System.Net.Http;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web;

static class CloudZip {
    const long Limit=8L*1024*1024*1024;
    public static HttpClientHandler NewHandler(Uri source) {
        if(!Allowed(source))throw new InvalidDataException("Unsupported download link.");
        // OneDrive can set a cookie on the first redirect even for anonymous ZIPs.
        // Each handler owns a fresh in-memory cookie jar for this download only.
        return new HttpClientHandler {
            AllowAutoRedirect=false, UseDefaultCredentials=false,
            UseCookies=source.IdnHost=="1drv.ms" || source.IdnHost=="onedrive.live.com"
        };
    }
    public static bool Allowed(Uri u,bool redirect=false) {
        if(u==null || !u.IsAbsoluteUri || u.Scheme!="https" || !u.IsDefaultPort || u.UserInfo!="")return false;
        string host=u.IdnHost.ToLowerInvariant();
        return host=="drive.google.com" || host=="drive.usercontent.google.com" ||
            host=="onedrive.live.com" || host=="1drv.ms" || host.EndsWith(".sharepoint.com",StringComparison.Ordinal) ||
            (redirect && (host.EndsWith(".googleusercontent.com",StringComparison.Ordinal) ||
                          host.EndsWith(".files.1drv.com",StringComparison.Ordinal) ||
                          host.EndsWith(".microsoftpersonalcontent.com",StringComparison.Ordinal) ||
                          host.EndsWith(".storage.live.com",StringComparison.Ordinal)));
    }
    public static Uri Direct(Uri input) {
        if(!Allowed(input))throw new InvalidDataException("Use a OneDrive or Google Drive HTTPS link.");
        if(input.IdnHost=="drive.usercontent.google.com")return input;
        var query=HttpUtility.ParseQueryString(input.Query);
        if(input.IdnHost=="drive.google.com"){
            var m=Regex.Match(input.AbsolutePath,@"^/file/d/([a-zA-Z0-9_-]+)(/|$)");
            string id=m.Success?m.Groups[1].Value:query["id"];
            if(!String.IsNullOrEmpty(id)&&Regex.IsMatch(id,"^[a-zA-Z0-9_-]+$")){
                string key=query["resourcekey"];
                return new Uri("https://drive.google.com/uc?export=download&id="+id+
                    (String.IsNullOrEmpty(key)?"":"&resourcekey="+Uri.EscapeDataString(key)));
            }
            return input;
        }
        if(input.AbsolutePath.TrimEnd('/')=="/download" || query["download"]=="1")return input;
        var b=new UriBuilder(input);
        query["download"]="1";b.Query=query.ToString();return b.Uri;
    }
    public static async Task<string> Fetch(Uri input,HttpMessageHandler handler,IProgress<string> progress,CancellationToken token) {
        string path=null;
        try {
            using(var client=new HttpClient(handler)){
                client.Timeout=TimeSpan.FromSeconds(45);
                client.DefaultRequestHeaders.UserAgent.ParseAdd("HeroesAsyncSetup/1.0");
                var url=Direct(input);
                for(int i=0;i<9;i++){
                    using(var r=await client.GetAsync(url,HttpCompletionOption.ResponseHeadersRead,token).ConfigureAwait(false)){
                        int code=(int)r.StatusCode;
                        if(code>=300 && code<400 && r.Headers.Location!=null){
                            var next=new Uri(url,r.Headers.Location);
                            if(!Allowed(next,true))throw new InvalidDataException("The provider requires a browser or sign-in.");
                            url=next;continue;
                        }
                        if(code==401 || code==403)throw new InvalidDataException("Access denied. Sign in or request permission in your browser.");
                        if(code==404)throw new InvalidDataException("This link is unavailable or has expired.");
                        if(code!=200)throw new InvalidDataException("The provider could not deliver this file.");
                        long size=r.Content.Headers.ContentLength??-1;
                        if(size>Limit)throw new InvalidDataException("The ZIP exceeds the 8 GB setup limit.");
                        using(var stream=await r.Content.ReadAsStreamAsync().ConfigureAwait(false))
                        using(token.Register(()=>stream.Dispose())){
                            var buf=new byte[131072];
                            int head=0;
                            while(head<4){
                                int n=await stream.ReadAsync(buf,head,4-head,token).ConfigureAwait(false);
                                if(n==0)break;
                                head+=n;
                            }
                            if(head!=4 || buf[0]!=80 || buf[1]!=75 || buf[2]!=3 || buf[3]!=4)
                                throw new InvalidDataException("This link returned a web page or folder instead of a ZIP. It may require sign-in.");
                            var target=Path.Combine(Path.GetTempPath(),"HeroesImport-"+Guid.NewGuid().ToString("N")+".zip");
                            using(var file=new FileStream(target,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                                path=target;
                                file.Write(buf,0,4);
                                long total=4;
                                var clock=System.Diagnostics.Stopwatch.StartNew();
                                progress.Report("BYTES|4|"+size+"|1|1|4|"+size+"|Game ZIP");
                                for(;;){
                                    int n=await stream.ReadAsync(buf,0,buf.Length,token).ConfigureAwait(false);
                                    if(n==0)break;
                                    total+=n;
                                    if(total>Limit)throw new InvalidDataException("The ZIP exceeds the 8 GB setup limit.");
                                    file.Write(buf,0,n);
                                    if(clock.ElapsedMilliseconds>=200){
                                        clock.Restart();
                                        progress.Report("BYTES|"+total+"|"+size+"|1|1|"+total+"|"+size+"|Game ZIP");
                                    }
                                }
                                if(size>=0 && total!=size)throw new InvalidDataException("The download was incomplete.");
                                progress.Report("BYTES|"+total+"|"+total+"|1|1|"+total+"|"+total+"|Game ZIP");
                            }
                        }
                        token.ThrowIfCancellationRequested();
                        using(var archive=ZipFile.OpenRead(path)){
                            if(archive.Entries.Count==0)throw new InvalidDataException("The ZIP is empty.");
                        }
                        return path;
                    }
                }
                throw new InvalidDataException("Too many redirects. Use the browser to complete the download.");
            }
        } catch {
            Discard(path);
            throw;
        }
    }
    public static void Discard(string path){
        if(path==null)return;
        try{File.Delete(path);}catch(IOException){}catch(UnauthorizedAccessException){}
    }
}
