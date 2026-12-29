using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Diagnostics;
using System.Drawing;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Threading.Tasks;

static class WindowsSetup {
    static string Install(string parent, string programs, string source,IProgress<string> progress=null,string testRoot=null) {
        string dest=Path.Combine(parent,"HeroesAsync-"+Build.Hash.Substring(0,12));
        string stage=Path.Combine(parent,"ha-"+Guid.NewGuid().ToString("N").Substring(0,12));
        if(Directory.Exists(stage))throw new IOException("Please start setup again.");
        string relative=@"HeroesAsync\Heroes Async.exe";
        Directory.CreateDirectory(parent);
        using(var zip=Assembly.GetExecutingAssembly().GetManifestResourceStream("player.zip"))
        using(var sha=SHA256.Create()) {
            if(BitConverter.ToString(sha.ComputeHash(zip)).Replace("-","")!=Build.Hash)
                throw new InvalidDataException("Download a new copy of the installer.");
            zip.Position=0;
            using(var archive=new ZipArchive(zip,ZipArchiveMode.Read)) archive.ExtractToDirectory(stage);
        }
        try {
        WindowsRuntime.Install(Path.Combine(stage,"HeroesAsync"),progress,System.Threading.CancellationToken.None);
        var probe=new ProcessStartInfo(Path.Combine(stage,relative),"--check");
        probe.UseShellExecute=false;
        using(var check=Process.Start(probe)) {
            check.WaitForExit();
            if(check.ExitCode!=0)throw new IOException("The player could not start. Check available disk space and try again.");
        }
        if(source!=null)GameSource.Import(stage,source,progress,testRoot);
        } catch {
            Directory.Delete(stage,true);
            throw;
        }
        if(Directory.Exists(dest)) dest=stage;
        else Directory.Move(stage,dest);
        string exe=Path.Combine(dest,relative);
        Directory.CreateDirectory(programs);
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
#if ACCOUNT_TEST
        dynamic link=shell.CreateShortcut(Path.Combine(programs,"Heroes Async - Account Test.lnk"));
#elif HOSTED
        dynamic link=shell.CreateShortcut(Path.Combine(programs,"Heroes Async.lnk"));
#else
        dynamic link=shell.CreateShortcut(Path.Combine(programs,"Heroes Async Online.lnk"));
#endif
        link.TargetPath=exe;
        link.WorkingDirectory=Path.GetDirectoryName(exe);
        link.IconLocation=Path.Combine(link.WorkingDirectory,@"runtime\HeroesAsyncRoster.exe")+",0";
        link.Save();
#if HOSTED
        // Per-user registration. A setup self-test must never claim the real URI.
        if(testRoot==null) {
            using(var key=Microsoft.Win32.Registry.CurrentUser.CreateSubKey(@"Software\Classes\heroesasync")) {
                key.SetValue("", "URL:Heroes Async");
                key.SetValue("URL Protocol", "");
                using(var command=key.CreateSubKey(@"shell\open\command"))
                    command.SetValue("", "\""+exe+"\" \"%1\"");
            }
        }
#endif
        return exe;
    }
    [STAThread]
    static int Main(string[] args) {
        if((args.Length==1 || args.Length==2) && args[0]=="--check") {
            string dir=Path.Combine(Path.GetTempPath(),"HeroesTest-"+Guid.NewGuid().ToString("N").Substring(0,12));
            try {
                Environment.SetEnvironmentVariable("LOCALAPPDATA",dir);
                string exe=Install(dir,Path.Combine(dir,"Programs"),args.Length==2?args[1]:null,testRoot:dir);
                File.WriteAllText(Path.Combine(dir,"verified.txt"),exe);
                return 0;
            } catch(Exception ex) {File.WriteAllText(Path.Combine(dir,"failed.txt"),ex.ToString());return 1;}
        }
        Application.EnableVisualStyles();
        LocalLogs.Start("Setup",false);
        using(var options=LocalLogs.Options()){
            if(options.ShowDialog()!=DialogResult.OK)return 0;
        }
        if(!WindowsRuntime.AcceptTerms())return 0;
        var form=new Form {Text="Heroes Async Setup",ClientSize=new Size(495,250),
            FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,StartPosition=FormStartPosition.CenterScreen,
            BackColor=Color.FromArgb(16,43,96),ForeColor=Color.White,Font=new Font("Segoe UI",11)};
        var title=new Label {Left=24,Top=19,Width=450,Height=44,Text="Heroes Async",ForeColor=Color.FromArgb(255,220,128),Font=new Font("Georgia",23,FontStyle.Bold)};
#if HOSTED
        var message=new Label {Left=26,Top=76,Width=440,Height=102,Text="Choose your Heroes III game files. After installation, create an account or sign in to play with friends."};
#elif ACCOUNT_TEST
        var message=new Label {Left=26,Top=76,Width=440,Height=102,Text="Install Heroes Async - Account Test for this Windows account. Create an account with a test email and password.\r\n\r\nGames stay on this PC. Playing requires Heroes III."};
#else
        var message=new Label {Left=26,Top=76,Width=440,Height=102,Text="Install for this Windows account. A shortcut will appear in Start as Heroes Async Online.\r\n\r\nYou’ll need a pilot login code and your own Heroes III installation to play."};
#endif
        var start=new Button {Left=264,Top=188,Width=205,Height=42,Text="Install and open",BackColor=title.ForeColor,ForeColor=form.BackColor,FlatStyle=FlatStyle.Flat};
        form.Controls.AddRange(new Control[]{title,message,start});
        var source=GameSource.Add(form,message,start);
        ComboBox modSelector;
        var hota=HotASetup.AddOption(form,Build.Mods,out modSelector);
#if HOSTED
        message.Text="Choose your Heroes III files or paste a shared link. After installation, create an account or sign in.";
#elif ACCOUNT_TEST
        message.Text="Set up your game, then register with a test email and password. Accounts and games stay on this PC.";
#else
        message.Text="Set up your game, then sign in with your pilot code. You can reopen Heroes Async Online from Start.";
#endif
        bool busy=false;
        form.FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};
        start.Click+=async (s,e)=>{
            var choice=(HotASetup.ModChoice)modSelector.SelectedItem;
            busy=true;start.Enabled=false;hota.Enabled=false;modSelector.Enabled=false;start.Text="Installing…";
            var meter=(SetupProgress)start.Tag;
            meter.Show("Preparing the player. Your game files will be checked next.");
            var progress=new Progress<string>(line=>{if(busy)meter.Show(line);});
            message.Text="Setting up the player and checking the installation. This may take a minute.";
            try {
                string selected=source();
                string exe=await Task.Run(()=>Install(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs"),Environment.GetFolderPath(Environment.SpecialFolder.Programs),selected,progress));
                if(choice.Id!="") {
                    try {
                        string runtime=Path.Combine(Path.GetDirectoryName(exe),"runtime");
                        var manager=HotASetup.InstallMod(runtime,choice);
                        meter.Show("Installing "+choice.Title+" in your separate VCMI profile.");
                        using(var process=Process.Start(manager)) {
                            await Task.Run(()=>process.WaitForExit());
                            if(process.ExitCode!=0)meter.Show(choice.Title+" was not installed. Your main game is ready.");
                        }
                    }
                    catch(Exception) {MessageBox.Show(form,choice.Title+" could not start. You can still play Heroes Async.");}
                }
                if(hota.Checked) {
                    try {
                        string runtime=Path.Combine(Path.GetDirectoryName(exe),"runtime");
                        var manager=new ProcessStartInfo(Path.Combine(runtime,"HeroesAsyncVCMI.exe"),""){
                            WorkingDirectory=runtime,UseShellExecute=false
                        };
                        meter.Show("Choose mods in the VCMI catalog. Close Mods to continue into Heroes Async.");
                        using(var process=Process.Start(manager)){
                            await Task.Run(()=>process.WaitForExit());
                            if(process.ExitCode!=0)MessageBox.Show(form,"Open Options \u2192 Mods in Heroes Async to try again.");
                        }
                    }
                    catch(Exception) {MessageBox.Show(form,"Open Options \u2192 Mods in Heroes Async to browse mods later.");}
                }
                LocalLogs.Write("Installed and starting player");
                Process.Start(exe,"--from-setup");
                busy=false;form.Close();
            } catch(Exception ex) {
                LocalLogs.Error("Setup stopped",ex);
                busy=false;start.Enabled=true;hota.Enabled=true;modSelector.Enabled=Build.Mods.Length>0;start.Text="Try again";
                meter.Show("Installation stopped. "+ex.Message);
                message.Text="Check the message below and try again.";
                MessageBox.Show(form,ex.Message,"Setup could not finish",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            }
        };
        Application.Run(form);
        LocalLogs.Write("Setup closed");
        return 0;
    }
}
