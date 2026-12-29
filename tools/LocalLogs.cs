using System;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using System.Drawing;

static class LocalLogs {
    static readonly string Root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"HeroesAsync");
    static string Dir {get{return Path.Combine(Root,"Logs");}}
    static string Setting {get{return Path.Combine(Root,"log-retention.txt");}}
    static string Sharing {get{return Path.Combine(Root,"share-diagnostics.txt");}}
    static bool Shared(){
        try{return File.ReadAllText(Sharing)=="yes";}catch{return false;}
    }
    static string file;
    public static string SessionPath {get{return File.Exists(file)?file:null;}}
    static FileStream lease;
    static bool ClearOnRestart(){
        try{return File.Exists(Setting)&&File.ReadAllText(Setting)=="restart";}catch{return false;}
    }
    public static void Start(string source,bool continuation){
        try{
            Directory.CreateDirectory(Dir);
            if((File.GetAttributes(Dir)&FileAttributes.ReparsePoint)!=0 || (File.GetAttributes(Root)&FileAttributes.ReparsePoint)!=0)throw new IOException();
            string id=Guid.NewGuid().ToString("N");
            file=Path.Combine(Dir,"session-"+id+".log");
            lease=new FileStream(file+".lock",FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None,1,FileOptions.DeleteOnClose);
            if(!continuation && ClearOnRestart()){
                foreach(string path in Directory.GetFiles(Dir,"*.log")){
                    var match=Regex.Match(Path.GetFileName(path),@"^(session-[a-f0-9]{32})(?:-(?:player|service|engine-[a-f0-9]{32}))?\.log$");
                    if(!match.Success && Path.GetFileName(path)!="import.log")continue;
                    if(match.Success && File.Exists(Path.Combine(Dir,match.Groups[1].Value+".log.lock")))continue;
                    try{if((File.GetAttributes(path)&FileAttributes.ReparsePoint)==0)File.Delete(path);}
                    catch(IOException){Write("Cleanup skipped busy log");}
                    catch(UnauthorizedAccessException){Write("Cleanup denied");}
                }
            }
            Write(source+" started pid="+Process.GetCurrentProcess().Id);
            AppDomain.CurrentDomain.UnhandledException+=(s,e)=>Error("Unhandled",e.ExceptionObject as Exception);
            Application.ThreadException+=(s,e)=>{Error("UI error",e.Exception);MessageBox.Show("An unexpected error occurred. Please restart Heroes Async.","Heroes Async");};
        }catch{file=null;}
    }
    public static void Prepare(ProcessStartInfo start){
        if(file!=null)start.EnvironmentVariables["HEROES_LOG_BASE"]=file.Substring(0,file.Length-4);
        else start.EnvironmentVariables.Remove("HEROES_LOG_BASE");
    }
    public static void Write(string text){
        if(file==null)return;
        try{lock(typeof(LocalLogs)){File.AppendAllText(file,DateTime.UtcNow.ToString("o")+" "+text+Environment.NewLine);}}
        catch(IOException){}catch(UnauthorizedAccessException){}
    }
    public static void Error(string stage,Exception ex){
        if(ex==null){Write(stage);return;}
        string msg=stage+" "+ex.GetType().Name+" HRESULT="+ex.HResult.ToString("X8");
        var trace=new StackTrace(ex,false);
        for(int i=0;i<Math.Min(trace.FrameCount,10);i++){
            var method=trace.GetFrame(i).GetMethod();
            if(method!=null)msg+=" "+method.Name+"+"+trace.GetFrame(i).GetILOffset();
        }
        Write(msg);
    }
    public static Form Options(){
        var bg=Color.FromArgb(16,43,96);
        var gold=Color.FromArgb(255,220,128);
        var f=new Form{Text="Heroes Async Setup | Diagnostics",ClientSize=new Size(600,548),StartPosition=FormStartPosition.CenterScreen,
            FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,Font=new Font("Segoe UI",11),BackColor=bg,ForeColor=Color.White};
        var keep=new RadioButton{Text="Keep logs",Left=30,Top=296,Width=510,Height=31,Checked=!ClearOnRestart()};
        var clear=new RadioButton{Text="Delete logs upon restarting",Left=30,Top=365,Width=520,Height=31,Checked=!keep.Checked};
        var share=new CheckBox{Text="Share diagnostic summaries automatically (optional)",Left=30,Top=71,Width=550,Height=36,Checked=Shared(),ForeColor=gold};
        var next=new Button{Text="Continue",Left=401,Top=482,Width=168,Height=43,FlatStyle=FlatStyle.Flat,ForeColor=bg,BackColor=gold};
        var view=new Button{Text="Open logs folder",Left=31,Top=482,Width=190,Height=43,FlatStyle=FlatStyle.Flat,ForeColor=gold};
        f.Controls.AddRange(new Control[]{
            new Label{Text="Help improve Heroes Async",Left=25,Top=16,Width=550,Height=48,Font=new Font("Georgia",21,FontStyle.Bold),ForeColor=gold},
            share,new Label{Text="When you end a turn or send a message, Cloudflare can send the result, timing, size range and connection issues to the developer’s private PC. Full logs, chat text, saves and account details are excluded. Leave this unchecked to play without sharing. Change it anytime in Options → Logs.",Left=30,Top=111,Width=540,Height=144},
            new Label{Text="Local logs on this PC",Left=28,Top=261,Width=550,Height=32,ForeColor=gold},
            keep,new Label{Text="Keep errors and crash details across restarts.",Left=52,Top=330,Width=516,Height=34},
            clear,new Label{Text="Clear earlier local logs when setup or the player restarts. Your games and account are kept.",Left=52,Top=399,Width=504,Height=66},
            view,next});
        view.Click+=(s,e)=>Process.Start("explorer.exe","\""+Dir+"\"");
        next.Click+=(s,e)=>{
            try{
                if(file==null)throw new IOException();
                File.WriteAllText(Setting,clear.Checked?"restart":"keep");
                File.WriteAllText(Sharing,share.Checked?"yes":"no");
                Write("Retention "+(clear.Checked?"restart":"keep"));
                f.DialogResult=DialogResult.OK;
            }catch(Exception ex){Error("Retention save",ex);MessageBox.Show(f,"Could not save your log choice. Check available space and folder permissions.");}
        };
        f.AcceptButton=next;
        return f;
    }
}
