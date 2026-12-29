using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;
using System.Threading;
using System.Net.Http;
using System.Collections.Generic;
using System.Runtime.InteropServices;

sealed class FolderDownload {
    readonly string directory;
    readonly HashSet<string> existing=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string,long> sizes=new Dictionary<string,long>(StringComparer.OrdinalIgnoreCase);
    [DllImport("shell32.dll")]
    static extern int SHGetKnownFolderPath(ref Guid id,uint flags,IntPtr token,out IntPtr path);
    public static string Downloads(){
        Guid id=new Guid("374DE290-123F-4565-9164-39C4925E467B");
        IntPtr p;
        if(SHGetKnownFolderPath(ref id,0,IntPtr.Zero,out p)!=0)return null;
        try{return Marshal.PtrToStringUni(p);}finally{Marshal.FreeCoTaskMem(p);}
    }
    public FolderDownload(string dir){
        directory=dir;
        foreach(string name in Directory.GetFiles(dir,"*.zip"))existing.Add(name);
    }
    public string Next(){
        foreach(string name in Directory.GetFiles(directory,"*.zip")){
            if(existing.Contains(name)||!name.EndsWith(".zip",StringComparison.OrdinalIgnoreCase))continue;
            var item=new FileInfo(name);
            if(!item.Exists || (item.Attributes & FileAttributes.ReparsePoint)!=0 || item.Length==0)continue;
            long last;
            if(!sizes.TryGetValue(name,out last)||last!=item.Length){sizes[name]=item.Length;continue;}
            try{using(File.Open(name,FileMode.Open,FileAccess.Read,FileShare.None)){}}
            catch(IOException){continue;}
            existing.Add(name);
            return name;
        }
        return null;
    }
}

sealed class SetupProgress {
    readonly Label status;
    readonly ProgressBar bar;
    readonly Stopwatch clock=new Stopwatch();
    string phase;
    public SetupProgress(Form form,Label label){
        status=label;
        bar=new ProgressBar{Left=28,Top=383,Width=579,Height=17,Visible=false,AccessibleName="Game file progress"};
        form.Controls.Add(bar);
    }
    public static string Size(long bytes){
        return bytes>=1000000 ? (bytes/1000000d).ToString("0.0")+" MB" :
            bytes>=1000 ? (bytes/1000d).ToString("0.0")+" KB" : bytes+" B";
    }
    static string Amount(long n,long total){
        return Size(n)+(total>0?" of "+Size(total):"");
    }
    public void Reset(){
        bar.Visible=false;bar.Value=0;phase=null;clock.Reset();
    }
    public void Show(string line){
        var f=line.Split('|');
        if(f.Length!=8 || (f[0]!="BYTES" && f[0]!="CHECK")){
            Reset();status.Text=line;return;
        }
        long done,total,current,length;
        if(!long.TryParse(f[1],out done)||!long.TryParse(f[2],out total)||
           !long.TryParse(f[5],out current)||!long.TryParse(f[6],out length)||done<0)return;
        if(phase!=f[0]){phase=f[0];clock.Restart();}
        bool known=total>0 && done<=total;
        bar.Style=known?ProgressBarStyle.Continuous:ProgressBarStyle.Marquee;
        bar.Visible=true;
        bar.Value=known?(int)(100d*done/total):0;
        string title=phase=="CHECK"?"Verifying and installing":"Downloading";
        string detail=title+"   "+Amount(done,known?total:-1)+(known?"   "+bar.Value+"%":"");
        double seconds=clock.Elapsed.TotalSeconds;
        if(seconds>=1 && done>0){
            double rate=done/seconds;
            detail+="   "+Size((long)rate)+"/s";
            if(known && done<total){
                var left=Math.Ceiling((total-done)/rate);
                detail+="   About "+(left>=60?Math.Ceiling(left/60)+" min":left+" sec")+" left";
            }
        }
        status.Text=detail+"\r\n"+(f[4]=="1"?f[7]:"File "+f[3]+" of "+f[4]+"   "+f[7]+"   "+Amount(current,length));
    }
}

static class GameSource {
    public static Form ImportChoice(bool google){
        string provider=google?"Google Drive":"OneDrive";
        var dialog=new Form {Text="Import from "+provider,ClientSize=new Size(604,328),
            StartPosition=FormStartPosition.CenterParent,FormBorderStyle=FormBorderStyle.FixedDialog,
            MaximizeBox=false,MinimizeBox=false,Font=new Font("Segoe UI",10),BackColor=bg,ForeColor=Color.White};
        dialog.Controls.Add(new Label{Text="How would you like to import your game?",Left=22,Top=16,
            Width=560,Height=38,Font=new Font("Georgia",16,FontStyle.Bold),ForeColor=gold});
        dialog.Controls.Add(new Label{Left=24,Top=65,Width=556,Height=74,
            Text="Browser download (recommended)\r\nClick Download (Baixar) once. Save the ZIP in your Downloads folder, then wait with Setup open. Heroes Async gets no access to your account."});
        string access=google?"Setup tries public access first. Google may ask to let Heroes Async read files across your Drive.":
            "Sign in with a personal Microsoft account. Files.Read allows reading your files and files shared with you. Cancel if asked to edit files.";
        dialog.Controls.Add(new Label{Left=24,Top=145,Width=556,Height=112,
            Text="Automatic import\r\n"+access+" Setup reads only the selected folder and does not save your token."});
        var manual=Action(dialog,"Browser download",22,267,205);
        var automatic=Action(dialog,"Automatic import",238,267,200);
        var cancel=Action(dialog,"Cancel",449,267,132);
        manual.DialogResult=DialogResult.No;
        automatic.DialogResult=DialogResult.Yes;
        cancel.DialogResult=DialogResult.Cancel;
        dialog.AcceptButton=manual;dialog.CancelButton=cancel;
        dialog.ActiveControl=manual;
        return dialog;
    }
    public static Form BrowserGuide(Uri source,bool folder,string problem){
        if(!Allowed(source))throw new ArgumentException("Unsupported download link.");
        string provider=source.IdnHost.Contains("google.com")?"Google Drive":"OneDrive";
        Uri target=folder || IsFolder(source)?source:CloudZip.Direct(source);
        bool failed=!String.IsNullOrEmpty(problem);
        var dialog=new Form{Text="Browser download | "+provider,ClientSize=new Size(604,failed?432:338),
            StartPosition=FormStartPosition.CenterParent,FormBorderStyle=FormBorderStyle.FixedDialog,
            MaximizeBox=false,MinimizeBox=false,Font=new Font("Segoe UI",10),BackColor=bg,ForeColor=Color.White};
        dialog.Controls.Add(new Label{Text="Download your game from "+provider,Left=22,Top=18,
            Width=562,Height=40,Font=new Font("Georgia",16,FontStyle.Bold),ForeColor=gold});
        int y=66;
        if(failed){
            dialog.Controls.Add(new TextBox{Left=24,Top=y,Width=556,Height=82,Multiline=true,
                ReadOnly=true,ScrollBars=ScrollBars.Vertical,Text=problem,TabStop=false});
            y+=94;
        }
        dialog.Controls.Add(new Label{Left=24,Top=y,Width=556,Height=148,
            Text="1. Choose Open browser below. Sign in to "+provider+" if asked.\r\n\r\n"+
                 "2. If the download doesn't start, click Download (Baixar) once.\r\n\r\n"+
                 "3. Save the ZIP in your Downloads folder. That's where Setup looks for it.\r\n\r\n"+
                 "4. Leave the ZIP closed. Wait for Setup to ask you to confirm it."});
        dialog.Tag=target;
        if(target!=source){
            var original=new CheckBox{Text="Open the original link instead if the download link fails",Left=24,Top=y+154,Width=556,Height=32};
            original.CheckedChanged+=(s,e)=>dialog.Tag=original.Checked?source:target;
            dialog.Controls.Add(original);
        }else{
            dialog.Controls.Add(new Label{Left=24,Top=y+160,Width=556,Height=32,ForeColor=gold,
                Text="Heroes Async won't ask for access to your drive."});
        }
        var launch=Action(dialog,"Open browser",382,y+208,198);
        var back=Action(dialog,"Back",24,y+208,122);
        launch.DialogResult=DialogResult.OK;
        back.DialogResult=DialogResult.Cancel;
        dialog.CancelButton=back;
        dialog.ActiveControl=launch;
        return dialog;
    }
    static readonly Color gold=Color.FromArgb(255,220,128);
    static readonly Color bg=Color.FromArgb(16,43,96);
    static Button Action(Control parent,string title,int x,int y,int width) {
        var b=new Button {Text=title,Left=x,Top=y,Width=width,Height=43,FlatStyle=FlatStyle.Flat,
            ForeColor=gold,BackColor=bg,Cursor=Cursors.Hand};
        parent.Controls.Add(b);
        return b;
    }
    public static bool Allowed(Uri u) {
        return CloudZip.Allowed(u);
    }
    public static bool IsFolder(Uri uri){
        if(!Allowed(uri))return false;
        string p=uri.AbsolutePath.ToLowerInvariant();
        return p.StartsWith("/f/") || p.StartsWith("/:f:/") || p.Contains("/folders/") ||
            p.Contains("/folderview") || p.EndsWith("/allitems.aspx");
    }
    public static Func<string> Add(Form form,Label message,Button start) {
        form.Text="Heroes Async Setup | Import options";
        form.ClientSize=new Size(636,639);
        message.SetBounds(28,70,575,58);
        var section=new Label {Text="Where are your Heroes III files?",Left=27,Top=136,Width=576,Height=32,
            ForeColor=gold,Font=new Font("Georgia",13,FontStyle.Bold)};
        var panel=new Panel {Left=28,Top=178,Width=580,Height=164};
        var selected=new TextBox {Left=28,Top=349,Width=579,ReadOnly=true,TabStop=false,Text="Choose a source above to continue."};
        var status=new Label {Left=26,Top=404,Width=581,Height=51,Font=new Font("Segoe UI",10),Text="Setup copies verified files. Your original game stays in place."};
        var meter=new SetupProgress(form,status);
        start.Tag=meter;
        form.Controls.AddRange(new Control[]{section,panel,selected,status});
        start.SetBounds(401,577,206,43);
        start.Enabled=false;
        string path=null,temp=null;
        var timer=new System.Windows.Forms.Timer{Interval=2000};
        FolderDownload pending=null;
        DateTime until=DateTime.MinValue;
        Action stop=()=>{timer.Stop();pending=null;};
        CancellationTokenSource active=null;
        form.FormClosing+=(s,e)=>{if(active!=null){e.Cancel=true;active.Cancel();}};
        form.FormClosed+=(s,e)=>{timer.Dispose();CloudZip.Discard(temp);};
        Action<string> choose=value=>{
            stop();
            meter.Reset();
            if(temp!=value){CloudZip.Discard(temp);temp=null;}
            path=value;selected.Text=temp==null?value:"Downloaded ZIP ready";start.Enabled=true;
            status.Text=File.Exists(value)?"ZIP ready. Choose Install and open to verify the files.":"Ready to check your game files. Cloud files may need to download first.";
        };
        Action<bool> folder=cloud=>{
            using(var d=new FolderBrowserDialog()){
                d.Description=cloud?"Choose a OneDrive or Google Drive folder available on this PC.":"Select your Heroes III game folder containing Data and Maps.";
                d.ShowNewFolderButton=false;
                if(cloud)d.SelectedPath=Environment.GetEnvironmentVariable("OneDrive")??"";
                if(d.ShowDialog(form)==DialogResult.OK)choose(d.SelectedPath);
            }
        };
        Action zip=()=>{
            using(var d=new OpenFileDialog {Title="Select a ZIP containing the full game folder",Filter="ZIP archive (*.zip)|*.zip",CheckFileExists=true}){
                if(d.ShowDialog(form)==DialogResult.OK)choose(d.FileName);
            }
        };
        var local=Action(panel,"Select Heroes III installation folder",0,108,578);
        var archive=Action(panel,"Choose a ZIP file",0,54,578);
        var cloudButton=Action(panel,"OneDrive or Google Drive",0,0,578);
        var cloudPanel=new Panel {Dock=DockStyle.Fill,Visible=false};
        panel.Controls.Add(cloudPanel);
        var browse=Action(cloudPanel,"Browse synced folder",0,0,224);
        var downloaded=Action(cloudPanel,"Select downloaded ZIP",235,0,230);
        var back=Action(cloudPanel,"Back",475,0,101);
        const string prompt="Paste a link to the game ZIP (recommended) or a shared folder.";
        var hint=new Label {Left=0,Top=50,Width=577,Height=28,Text=prompt};
        var isFolder=new CheckBox{Left=0,Top=78,Width=577,Height=26,Text="Shared folder (uncheck for a ZIP file)"};
        var link=new TextBox {Left=0,Top=117,Width=395};
        cloudPanel.Controls.AddRange(new Control[]{hint,link,isFolder});
        var open=Action(cloudPanel,"Download ZIP",403,108,173);
        isFolder.CheckedChanged+=(s,e)=>{if(active==null)open.Text=isFolder.Checked?"Import folder":"Download ZIP";};
        link.TextChanged+=(s,e)=>{
            Uri value;
            isFolder.Checked=Uri.TryCreate(link.Text.Trim(),UriKind.Absolute,out value)&&IsFolder(value);
            hint.Text=Allowed(value)?(value.IdnHost.Contains("google.com")?"Google Drive":"OneDrive")+(isFolder.Checked?" folder detected. A ZIP link downloads in one go.":" link detected. Choose Download ZIP for a single file."):prompt;
        };
        timer.Tick+=(s,e)=>{
            if(pending==null)return;
            if(DateTime.UtcNow>until){stop();selected.Text="Setup stopped watching Downloads after 45 minutes.";status.Text="Let the download finish. Then click Select downloaded ZIP above. You don't need to download it again.";return;}
            string candidate;
            try{candidate=pending.Next();}
            catch(Exception){stop();selected.Text="Setup can't check Downloads.";status.Text="Let the download finish. Then click Select downloaded ZIP above.";return;}
            if(candidate==null)return;
            timer.Stop();
            if(MessageBox.Show(form,"Is this the game you downloaded?\r\n\r\n"+Path.GetFileName(candidate)+"\r\n\r\nIf so, choose Yes, then Install and open. Otherwise choose No to keep waiting.",
                "Confirm game files",MessageBoxButtons.YesNo,MessageBoxIcon.Question)==DialogResult.Yes)choose(candidate);
            else timer.Start();
        };
        Action<Uri,bool,string> browser=(uri,folderLink,problem)=>{
            using(var guide=BrowserGuide(uri,folderLink,problem)){
                if(guide.ShowDialog(form)!=DialogResult.OK)return;
                uri=(Uri)guide.Tag;
            }
            stop();
            CloudZip.Discard(temp);temp=null;path=null;start.Enabled=false;
            try{pending=new FolderDownload(FolderDownload.Downloads());}catch(Exception){pending=null;}
            try{Process.Start(new ProcessStartInfo(uri.AbsoluteUri){UseShellExecute=true});link.Clear();isFolder.Checked=false;}
            catch{stop();status.Text="Open the link in your browser and choose Download.";return;}
            selected.Text="Save the ZIP in your Downloads folder.";
            if(pending!=null){
                until=DateTime.UtcNow.AddMinutes(45);timer.Start();
                status.Text="If the download hasn't started, click Download (Baixar) once. Then wait with Setup open. You don't need to open the ZIP. Saved elsewhere? Click Select downloaded ZIP.";
            }else status.Text="When your download finishes, choose Select downloaded ZIP.";
        };
        local.Click+=(s,e)=>folder(false);
        archive.Click+=(s,e)=>zip();
        cloudButton.Click+=(s,e)=>{cloudPanel.Show();cloudPanel.BringToFront();link.Focus();};
        browse.Click+=(s,e)=>{stop();folder(true);};
        downloaded.Click+=(s,e)=>{stop();zip();};
        back.Click+=(s,e)=>{stop();link.Clear();cloudPanel.Hide();if(path==null){selected.Text="Choose a source above to continue.";status.Text="Only verified game files are copied to this PC.";}};
        open.Click+=async (s,e)=>{
            if(active!=null){active.Cancel();return;}
            Uri uri;
            if(!Uri.TryCreate(link.Text.Trim(),UriKind.Absolute,out uri)||!Allowed(uri)){
                status.Text="Use an HTTPS link from OneDrive or Google Drive.";return;
            }
            bool shared=isFolder.Checked,google=uri.IdnHost.Contains("google.com");
            stop();
            if(shared){
                using(var dialog=ImportChoice(google)){
                    var choice=dialog.ShowDialog(form);
                    if(choice==DialogResult.No){browser(uri,shared,null);return;}
                    if(choice!=DialogResult.Yes)return;
                }
            }
            var request=new CancellationTokenSource(TimeSpan.FromMinutes(45));
            active=request;
            CloudZip.Discard(temp);temp=null;path=null;start.Enabled=false;
            selected.Text="Checking shared link...";
            status.Text="Contacting the storage provider...";
            open.Text="Cancel";
            foreach(Control c in panel.Controls)if(c!=cloudPanel)c.Enabled=false;
            isFolder.Enabled=browse.Enabled=downloaded.Enabled=back.Enabled=link.Enabled=false;
            try{
                System.Net.ServicePointManager.SecurityProtocol=System.Net.SecurityProtocolType.Tls12;
                var progress=new Progress<string>(text=>{if(active==request && !request.IsCancellationRequested)meter.Show(text);});
                try{
                    if(shared && google && CloudFolder.Has("GOOGLE_API_KEY"))
                        temp=await CloudFolder.Fetch(uri,false,progress,request.Token);
                    else if(!shared || google){
                        var handler=new HttpClientHandler{AllowAutoRedirect=false,UseCookies=false,UseDefaultCredentials=false};
                        temp=await CloudZip.Fetch(uri,handler,progress,request.Token);
                    }
                }catch(Exception publicError){
                    CloudFolder.Log("public "+publicError.GetType().Name);
                    request.Token.ThrowIfCancellationRequested();
                    if(!shared)throw;
                    string provider=google?"Google":"Microsoft";
                    if(!CloudFolder.CanLogin(google))
                        throw new InvalidDataException("The provider did not return a public archive. "+provider+" sign-in is not configured in this build. Your folder may still be accessible in the browser.");
                }
                if(temp==null){
                    string provider=google?"Google":"Microsoft";
                    status.Text="Complete "+provider+" sign-in. Setup will download the required files.";
                    CloudFolder.Log(provider+" sign-in started");
                    temp=await CloudFolder.Fetch(uri,true,progress,request.Token);
                }
                request.Token.ThrowIfCancellationRequested();
                link.Clear();choose(temp);
                status.Text="Downloaded "+SetupProgress.Size(new FileInfo(temp).Length)+". Choose Install and open to verify the game files.";
            }catch(Exception ex){
                meter.Reset();
                CloudFolder.Log("import stopped "+ex.GetType().Name);
                selected.Text="No game files selected.";
                if(request.IsCancellationRequested)status.Text="Download stopped. Try again or choose a local ZIP.";
                else{
                    string reason=ex is InvalidDataException ? ex.Message : "The ZIP could not be downloaded. Check your connection and free space.";
                    status.Text="Setup couldn't download the files. Try again or choose a saved ZIP.";
                    var log=LocalLogs.SessionPath;
                    reason+=log==null?"\r\n\r\nSession log unavailable.":"\r\n\r\nSession log:\r\n"+log;
                    browser(uri,shared,reason);
                }
            }finally{
                active=null;request.Dispose();open.Text=isFolder.Checked?"Import folder":"Download ZIP";
                foreach(Control c in panel.Controls)c.Enabled=true;
                isFolder.Enabled=browse.Enabled=downloaded.Enabled=back.Enabled=link.Enabled=true;
            }
        };
        start.EnabledChanged+=(s,e)=>{panel.Enabled=start.Enabled || path==null;};
        return ()=>path;
    }
    public static void Import(string stage,string source,IProgress<string> progress,string testRoot=null) {
        string app=Path.Combine(stage,"HeroesAsync");
        var run=new ProcessStartInfo(Path.Combine(app,@"python\python.exe"),@"-E -s -S -B platform_app\windows_import.py");
        run.WorkingDirectory=app;run.UseShellExecute=false;run.CreateNoWindow=true;run.RedirectStandardError=true;
        run.EnvironmentVariables["HEROES_SETUP_SOURCE"]=source;
        run.RedirectStandardOutput=true;
        run.EnvironmentVariables["HEROES_IMPORT_PROGRESS"]="1";
#if ACCOUNT_TEST
        run.EnvironmentVariables["LOCALAPPDATA"]=Path.Combine(stage,"profile");
#else
        run.EnvironmentVariables["LOCALAPPDATA"]=Path.Combine(stage,"import");
#endif
        CloudFolder.Log("Checking installation files");
        using(var p=Process.Start(run)){
            var errors=p.StandardError.ReadToEndAsync();
            string line;
            while((line=p.StandardOutput.ReadLine())!=null)
                if(progress!=null && line.StartsWith("CHECK|"))progress.Report(line);
            string error=errors.GetAwaiter().GetResult().Trim();
            p.WaitForExit();
            CloudFolder.Log("Installation file check exit "+p.ExitCode);
            if(p.ExitCode!=0)throw new InvalidDataException(error.Length>0 && error.Length<260 ? error : "Could not verify game files. Choose another folder or ZIP.");
        }
#if !ACCOUNT_TEST
        string content=@"HeroesAsync\WindowsPlayer\content";
        string dest=Path.Combine(testRoot??Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),content);
        string src=Path.Combine(stage,"import",content);
        Directory.CreateDirectory(Path.GetDirectoryName(dest));
        if(!Directory.Exists(dest))Directory.Move(src,dest);
        else {
            foreach(string file in Directory.GetFiles(src,"*",SearchOption.AllDirectories)){
                string target=Path.Combine(dest,file.Substring(src.Length+1));
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                if(!File.Exists(target))File.Move(file,target);
            }
            Directory.Delete(src,true);
        }
#endif
    }
}
