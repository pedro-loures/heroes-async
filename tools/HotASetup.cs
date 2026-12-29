using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;

static class HotASetup {
    const string Page="https://h3hota.com/en/download";
    static readonly Color navy=Color.FromArgb(16,43,96), gold=Color.FromArgb(255,220,128);

    public sealed class ModChoice {
        public readonly string Id;
        public readonly string Title;
        public readonly string Hint;
        public ModChoice(string id,string title,string hint) {
            Id=id; Title=title; Hint=hint;
        }
        public override string ToString(){return Title;}
    }

    public static ProcessStartInfo InstallMod(string runtime, ModChoice choice) {
        if(choice==null || choice.Id=="")return null;
        return new ProcessStartInfo(Path.Combine(runtime,"HeroesAsyncVCMI.exe"),"--install-"+choice.Id){
            WorkingDirectory=runtime,UseShellExecute=false
        };
    }

    public static CheckBox AddOption(Form form, ModChoice[] mods, out ComboBox selector) {
        var section=new Panel {Left=28,Top=457,Width=579,Height=105,BackColor=Color.FromArgb(11,29,60)};
        var caption=new Label {Left=13,Top=11,Width=172,Height=26,Text="Optional VCMI mod",ForeColor=gold,
            Font=new Font("Segoe UI",11,FontStyle.Bold)};
        var menu=new ComboBox {Left=193,Top=8,Width=370,DropDownStyle=ComboBoxStyle.DropDownList,
            AccessibleName="Optional VCMI mod",Enabled=mods.Length>0};
        selector=menu;
        menu.Items.Add(new ModChoice("","No mod","Choose a mod later in Options \u2192 Mods."));
        menu.Items.AddRange(mods);
        var note=new Label {Left=13,Top=41,Width=550,Height=25,Font=new Font("Segoe UI",10),ForeColor=Color.White};
        menu.SelectedIndexChanged+=(s,e)=>note.Text=((ModChoice)menu.SelectedItem).Hint;
        menu.SelectedIndex=0;
        var local=new CheckBox {Left=15,Top=68,Width=540,Height=30,ForeColor=Color.White,
            Text="Browse VCMI mods after setup (including HotA)"};
        section.Controls.AddRange(new Control[]{caption,menu,note,local});
        form.Controls.Add(section);
        return local;
    }

    static Button ActionButton(string label,int x,int width) {
        return new Button {Text=label,Left=x,Top=306,Width=width,Height=43,
            BackColor=gold,ForeColor=navy,FlatStyle=FlatStyle.Flat};
    }

    public static bool IsInstaller(string file) {
        return Regex.IsMatch(Path.GetFileName(file),@"\AHotA[_ -]?[0-9]+(?:\.[0-9]+){1,3}[_ -]setup(?: \([0-9]+\))?\.exe\z",
               RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }

    public static Form Dialog() {
        var form=new Form {Text="Heroes Async | Mods",ClientSize=new Size(650,375),
            FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false,
            StartPosition=FormStartPosition.CenterScreen,BackColor=navy,ForeColor=Color.White,Font=new Font("Segoe UI",11)};
        var heading=new Label {Text="Horn of the Abyss",Left=24,Top=16,Width=602,Height=44,
            ForeColor=gold,Font=new Font("Georgia",21,FontStyle.Bold)};
        var intro=new Label {Left=26,Top=70,Width=594,Height=54,
            Text="This installs the original Windows expansion. Its maps are still being tested for Heroes Async."};
        var instructions=new Label {Left=26,Top=126,Width=594,Height=130,
            Text="1. Open the official site. Save the Windows setup file in Downloads.\r\n\r\n2. Come back here and choose the installer you saved.\r\n\r\n3. In HotA setup, choose your Heroes III Complete, Shadow of Death or existing HotA game folder. Avoid HD Edition."};
        var status=new Label {Left=26,Top=257,Width=600,Height=47,ForeColor=gold,
            Text="Already downloaded it? Go straight to Choose installer."};
        var browser=ActionButton("Open official site",28,185);
        var choose=ActionButton("Choose installer",229,202);
        var close=ActionButton("Close",488,134);
        close.DialogResult=DialogResult.Cancel;
        form.CancelButton=close;
        close.Click+=(s,e)=>form.Close();
        browser.Click+=(s,e)=>{
            try {
                Process.Start(new ProcessStartInfo(Page){UseShellExecute=true});
                status.Text="After the download finishes, choose the file from Downloads.";
            } catch(Exception) {status.Text="Could not open the site. Check your connection and try again, or visit "+Page;}
        };
        choose.Click+=(s,e)=>{
            using(var picker=new OpenFileDialog()){
                picker.Title="Choose the HotA setup file you downloaded";
                picker.Filter="HotA setup (HotA*.exe)|HotA*.exe";
                picker.InitialDirectory=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),"Downloads");
                picker.RestoreDirectory=true;
                if(picker.ShowDialog(form)!=DialogResult.OK)return;
                string file=picker.FileName;
                try {
                    if(!IsInstaller(file) || new Uri(file).IsUnc || (File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0){
                        status.Text="Choose the original HotA setup file saved on this PC.";
                        return;
                    }
                    string prompt="Open this program?\r\n\r\n"+file+"\r\n\r\nHeroes Async cannot verify its publisher. Continue only if you downloaded it from the official HotA site. HotA setup can change your selected game folder.";
                    if(MessageBox.Show(form,prompt,"Open HotA setup",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
                    Process.Start(new ProcessStartInfo(file){UseShellExecute=true,WorkingDirectory=Path.GetDirectoryName(file)});
                    status.Text="Finish in the HotA setup window. You can close this screen.";
                } catch(Exception) {status.Text="Setup did not start. Try again or use Options \u2192 Mods later.";}
            }
        };
        form.Controls.AddRange(new Control[]{heading,intro,instructions,status,browser,choose,close});
        return form;
    }
#if MODS_APP
    [STAThread]
    static void Main(){
        Application.EnableVisualStyles();
        using(var form=Dialog())Application.Run(form);
    }
#endif
}
