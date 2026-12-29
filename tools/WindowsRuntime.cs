using System;
using System.IO;
using System.IO.Compression;
using System.Net.Http;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Drawing;

// The player does not distribute the two standalone Microsoft runtime DLLs.
// Use only the pinned files from Python.org. No machine-wide installation.
static class WindowsRuntime {
    const string Url="https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip";
    const int Size=11133606;
    const string Digest="4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3";
    static readonly string[] Names={"vcruntime140.dll","vcruntime140_1.dll"};
    static readonly string[] Hashes={
        "052ad6a20d375957e82aa6a3c441ea548d89be0981516ca7eb306e063d5027f4",
        "6a99bc0128e0c7d6cbbf615fcc26909565e17d4ca3451b97f8987f9c6acbc6c8"};
    static readonly object Gate=new object();
    static byte[][] verified;

    public static bool AcceptTerms(){
        using(var dialog=new Form{Text="Heroes Async | Windows setup",StartPosition=FormStartPosition.CenterScreen,
                ClientSize=new Size(620,454),Font=new Font("Segoe UI",10),FormBorderStyle=FormBorderStyle.FixedDialog,
                MaximizeBox=false,MinimizeBox=false})
        using(var reader=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("windows-terms.txt"))){
            var intro=new Label{Left=20,Top=14,Width=580,Height=80,
                Text="Setup needs an internet connection to get two Windows files from Python.org (11 MB). These terms apply only to the Microsoft code used by Python. Choose Agree and continue to accept them."};
            var terms=new TextBox{Left=20,Top=98,Width=580,Height=292,ReadOnly=true,
                Multiline=true,ScrollBars=ScrollBars.Vertical,Text=reader.ReadToEnd().Replace("\r\n","\n").Replace("\n","\r\n"),
                AccessibleName="Windows component terms"};
            var cancel=new Button{Text="Cancel",Left=302,Top=402,Width=100,Height=36,DialogResult=DialogResult.Cancel};
            var agree=new Button{Text="Agree and continue",Left=412,Top=402,Width=188,Height=36,DialogResult=DialogResult.OK};
            dialog.Controls.AddRange(new Control[]{intro,terms,cancel,agree});
            dialog.CancelButton=cancel;
            return dialog.ShowDialog()==DialogResult.OK;
        }
    }

    static void Check(byte[] data,string digest){
        using(var sha=SHA256.Create())
            if(BitConverter.ToString(sha.ComputeHash(data)).Replace("-","").ToLowerInvariant()!=digest)
                throw new InvalidDataException("The Windows download could not be verified. Try again.");
    }
    internal static byte[][] Verify(byte[] data){
        if(data.Length!=Size)throw new InvalidDataException("The Windows download was incomplete. Try again.");
        Check(data,Digest);
        var files=new byte[Names.Length][];
        using(var zip=new ZipArchive(new MemoryStream(data,false),ZipArchiveMode.Read)){
            for(int i=0;i<Names.Length;i++){
                using(var input=zip.GetEntry(Names[i]).Open())
                using(var result=new MemoryStream()){
                    input.CopyTo(result);files[i]=result.ToArray();Check(files[i],Hashes[i]);
                }
            }
        }
        return files;
    }
    static async Task<byte[][]> Download(IProgress<string> progress,CancellationToken token){
        // Legacy .NET Framework clients can otherwise offer only TLS 1.0.
        if((int)System.Net.ServicePointManager.SecurityProtocol!=0)
            System.Net.ServicePointManager.SecurityProtocol=System.Net.SecurityProtocolType.Tls12;
        using(var handler=new HttpClientHandler{AllowAutoRedirect=false,UseCookies=false})
        using(var client=new HttpClient(handler))
        using(var timeout=CancellationTokenSource.CreateLinkedTokenSource(token)){
            timeout.CancelAfter(TimeSpan.FromMinutes(4));
            client.Timeout=TimeSpan.FromMinutes(4);
            client.DefaultRequestHeaders.UserAgent.ParseAdd("HeroesAsyncSetup/1.0");
            using(var response=await client.GetAsync(Url,HttpCompletionOption.ResponseHeadersRead,timeout.Token).ConfigureAwait(false)){
                response.EnsureSuccessStatusCode();
                using(var stream=await response.Content.ReadAsStreamAsync().ConfigureAwait(false))
                using(timeout.Token.Register(()=>stream.Dispose()))
                using(var data=new MemoryStream(Size)){
                    byte[] buf=new byte[65536];int n;int last=-1;
                    while((n=await stream.ReadAsync(buf,0,buf.Length,timeout.Token).ConfigureAwait(false))>0){
                        if(data.Length+n>Size)throw new InvalidDataException("Unexpected Windows download size.");
                        data.Write(buf,0,n);
                        int percent=(int)(100*data.Length/Size);
                        if(progress!=null && percent!=last)progress.Report("Getting Windows files from Python.org... "+percent+"%");
                        last=percent;
                    }
                    return Verify(data.ToArray());
                }
            }
        }
    }
    public static void Install(string root,IProgress<string> progress,CancellationToken token){
        lock(Gate){
            token.ThrowIfCancellationRequested();
            if(verified==null){
                if(progress!=null)progress.Report("Getting Windows files from Python.org (11 MB)...");
                try{verified=Download(progress,token).GetAwaiter().GetResult();}
                catch(Exception ex){
                    token.ThrowIfCancellationRequested();
                    throw new IOException("Setup could not download and verify the Windows files from Python.org. Check your internet connection and try again.",ex);
                }
            }
            token.ThrowIfCancellationRequested();
            for(int i=0;i<Names.Length;i++)
                using(var f=new FileStream(Path.Combine(root,"python",Names[i]),FileMode.CreateNew,FileAccess.Write))
                    f.Write(verified[i],0,verified[i].Length);
        }
    }
}
