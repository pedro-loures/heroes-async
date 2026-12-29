using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

static class CloudFolder {
    public static void Log(string eventName){
        LocalLogs.Write("Import "+eventName);
    }
    public static bool Has(string setting){
        return !String.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("HEROES_"+setting));
    }
    public static bool CanLogin(bool google){
        return !google || (Has("GOOGLE_CLIENT_ID") && Has("GOOGLE_CLIENT_SECRET"));
    }
    static void Extract(string work){
        var assembly=Assembly.GetExecutingAssembly();
        using(var zip=assembly.GetManifestResourceStream("player.zip"))
        using(var archive=new ZipArchive(zip,ZipArchiveMode.Read)){
            foreach(var item in archive.Entries){
                if(!item.FullName.StartsWith("HeroesAsync/"))continue;
                string name=item.FullName.Substring("HeroesAsync/".Length);
                if(name!="content.json" && name!="cloud/maps.json" && name!="platform_app/music.json" && !name.StartsWith("python/"))continue;
                if(name.EndsWith("/")||name.StartsWith("python/tcl/"))continue;
                string dest=Path.GetFullPath(Path.Combine(work,name));
                if(!dest.StartsWith(work+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new IOException();
                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                item.ExtractToFile(dest);
            }
        }
        using(var script=assembly.GetManifestResourceStream("cloud_folder.py"))
        using(var dest=File.Create(Path.Combine(work,"cloud_folder.py")))script.CopyTo(dest);
    }
    public static Task<string> Fetch(Uri link,bool login,IProgress<string> progress,CancellationToken token){
        return Task.Run(()=>{
            string work=Path.Combine(Path.GetTempPath(),"HeroesFolder-"+Guid.NewGuid().ToString("N"));
            string target=work+".zip";
            try{
                Directory.CreateDirectory(work);
                Extract(work);
                WindowsRuntime.Install(work,progress,token);
                token.ThrowIfCancellationRequested();
                var start=new ProcessStartInfo(Path.Combine(work,@"python\python.exe"),
                    "-I -S -B cloud_folder.py "+(login?"login":"public")+" \""+target+"\"");
                start.WorkingDirectory=work;
                start.UseShellExecute=false;
                start.CreateNoWindow=true;
                start.RedirectStandardInput=true;
                start.RedirectStandardOutput=true;
                start.EnvironmentVariables["PATH"]=Environment.SystemDirectory;
                using(var p=Process.Start(start))
                using(token.Register(()=>{try{if(!p.HasExited)p.Kill();}catch(InvalidOperationException){}})){
                    p.StandardInput.WriteLine(Convert.ToBase64String(Encoding.UTF8.GetBytes(link.AbsoluteUri)));
                    p.StandardInput.Close();
                    string line,detail="Import helper stopped";
                    while((line=p.StandardOutput.ReadLine())!=null){
                        if(System.Text.RegularExpressions.Regex.IsMatch(line,@"^STATUS [A-Za-z0-9 ._-]{1,96}$")){
                            detail=line.Substring(7);
                            Log(detail);
                        }else progress.Report(line);
                    }
                    p.WaitForExit();
                    token.ThrowIfCancellationRequested();
                    if(p.ExitCode!=0 && detail.StartsWith("Checking Microsoft permission - "))
                        throw new InvalidDataException("Setup could not confirm read-only access. It stopped before opening the folder. You can use Browser download instead.");
                    if(p.ExitCode!=0 && detail.StartsWith("Resolving OneDrive share - HTTP 403"))
                        throw new InvalidDataException("OneDrive denied read-only access to this link. Check that the folder is shared with the account you used, or choose Browser download.");
                    Log("helper exit "+p.ExitCode);
                    if(p.ExitCode!=0)throw new InvalidDataException(detail+"."+(p.ExitCode==3?" Choose the complete game folder containing Data and Maps.":""));
                }
                return target;
            }catch{
                CloudZip.Discard(target);throw;
            }finally{
                try{if(Directory.Exists(work))Directory.Delete(work,true);}catch(IOException){}catch(UnauthorizedAccessException){}
            }
        },token);
    }
}
