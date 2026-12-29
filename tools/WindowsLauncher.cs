using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;

static class WindowsLauncher {
    [STAThread]
    static int Main(string[] args) {
        bool check = args.Length == 1 && args[0] == "--check";
        if(!check)LocalLogs.Start("Launcher",args.Length==1 && args[0]=="--from-setup");
        try {
            string root = AppDomain.CurrentDomain.BaseDirectory;
#if HOSTED
            // Never forward arbitrary URL text to the interpreter.
            string mode=check ? "--hosted-check" : "--hosted";
            if(args.Length!=0 && !check && !(args.Length==1 && args[0]=="--from-setup")) {
                if(args.Length!=1)return 2;
                var match=System.Text.RegularExpressions.Regex.Match(args[0],
                    @"\Aheroesasync://play/([a-f0-9]{64})/?\z");
                if(!match.Success)return 2;
                mode="--hosted "+match.Groups[1].Value;
            }
#endif
            var start = new ProcessStartInfo(Path.Combine(root, @"python\python.exe"),
#if ACCOUNT_TEST
                @"-E -s -S -B platform_app\account_test.py" + (check ? " --check" : ""));
#elif HOSTED
                @"-E -s -S -B platform_app\" + (check ? "windows_player.py " : "windows_updater.py ") + mode);
#else
                @"-E -s -S -B platform_app\windows_player.py " + (check ? "--ui-test" : "--online"));
#endif
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            LocalLogs.Prepare(start);
            start.EnvironmentVariables["PATH"] = Environment.SystemDirectory + ";" +
                Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            start.EnvironmentVariables["TCL_LIBRARY"] = Path.Combine(root,@"python\tcl\tcl8.6");
            start.EnvironmentVariables["TK_LIBRARY"] = Path.Combine(root,@"python\tcl\tk8.6");
            using (var game = Process.Start(start)) {
                game.WaitForExit();
                LocalLogs.Write("Player exit "+game.ExitCode);
                if (game.ExitCode == 0) return 0;
                throw new Exception("The player could not start. Run Heroes Async Setup again.");
            }
        } catch (Exception ex) {
            LocalLogs.Error("Launcher failed",ex);
            if (!check) MessageBox.Show(ex.Message, "Heroes Async", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
