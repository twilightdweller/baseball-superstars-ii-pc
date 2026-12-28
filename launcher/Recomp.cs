using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;

// Easy Setup and Play share the game build, but never enter the standalone installer.
internal static class Recomp
{
    static void Progress(int percent, string text)
    {
        Console.WriteLine("progress {0} {1}", (percent / 100.0).ToString("0.##", CultureInfo.InvariantCulture), text);
    }

    static int Fail(string reason)
    {
        Console.Error.WriteLine(reason);
        return 1;
    }

    static int WrongInput(string reason)
    {
        Console.WriteLine("wrong-input game " + reason);
        return 1;
    }

    internal static int Run(string[] args)
    {
        // A Windows GUI executable can have redirected pipes without a console.
        var utf8 = new UTF8Encoding(false);
        Console.SetOut(new StreamWriter(Console.OpenStandardOutput(), utf8) { AutoFlush = true });
        Console.SetError(new StreamWriter(Console.OpenStandardError(), utf8) { AutoFlush = true });
        try
        {
            string data = null, apk = null;
            bool download = false, mute = false;
            if (args.Length == 0 || (args[0] != "--prepare" && args[0] != "--play"))
                return Fail("Use Set Up or Play on the game's RecompLauncher page.");
            bool prepare = args[0] == "--prepare";
            for (int i = 1; i < args.Length; ++i)
            {
                string arg = args[i];
                if (arg == "--data" && data == null && i + 1 < args.Length) data = args[++i];
                else if (prepare && arg.StartsWith("--game=", StringComparison.Ordinal) && apk == null)
                    apk = arg.Substring(7);
                else if (prepare && arg == "--game" && apk == null && i + 1 < args.Length) apk = args[++i];
                else if (prepare && arg == "--download-tools") download = true;
                else if (!prepare && arg == "--mute") mute = true;
                else return Fail("Unknown or incomplete launcher option. Check the launch options.");
            }
            string managed = Environment.GetEnvironmentVariable("RECOMPLAUNCHER_DATA");
            if (!String.IsNullOrWhiteSpace(managed)) data = managed;
            if (String.IsNullOrWhiteSpace(data)) return Fail("Pass --data <folder> or set RECOMPLAUNCHER_DATA.");
            data = Path.GetFullPath(data);
            string folder = Path.Combine(data, "game");
            string game = Path.Combine(folder, Installer.Game);
            string stamp = Path.Combine(folder, "build.stamp");
            if (!prepare) return Play(data, game, stamp, mute);

            string cache = Path.Combine(data, "cache");
            Directory.CreateDirectory(cache);
            // The OS releases this lock even if the launcher stops the process tree.
            using (new FileStream(Path.Combine(cache, "bs2.lock"), FileMode.OpenOrCreate,
                                  FileAccess.ReadWrite, FileShare.None, 1, FileOptions.DeleteOnClose))
                return Prepare(game, stamp, Path.Combine(cache, "bs2"), apk, download);
        }
        catch (Exception e) { return Fail(e.Message); }
    }

    static string Signature(string game)
    {
        return BuildInfo.GameBuild + " " + BuildInfo.Apk + " " + Installer.Hash(game);
    }

    static bool Current(string game, string stamp)
    {
        return File.Exists(game) && File.Exists(stamp) && File.ReadAllText(stamp) == Signature(game);
    }

    static int Prepare(string game, string stamp, string work, string apk, bool download)
    {
        // Only the private scratch directory is disposable. Never clear data, saves or TEMP.
        if (Directory.Exists(work))
        {
            if ((File.GetAttributes(work) & FileAttributes.ReparsePoint) != 0 ||
                (!File.Exists(Path.Combine(work, ".bs2-work")) && Directory.GetFileSystemEntries(work).Length != 0))
                return Fail("Setup cannot reuse " + work + ". Move it aside and try again.");
            Directory.Delete(work, true);
        }
        string kept = Path.Combine(Path.GetDirectoryName(game), "source.apk");
        Progress(1, "Checking your APK");
        // Never accept a newly chosen, wrong copy just because the old build works.
        if (apk != null)
        {
            string problem = Installer.ApkProblem(apk);
            if (problem != null) return WrongInput(problem);
        }
        if (Current(game, stamp))
        {
            Progress(100, "Already built");
            return 0;
        }
        if (apk == null)
        {
            apk = kept;
            if (Installer.ApkProblem(apk) != null)
                return WrongInput("Choose the supported APK to build the game.");
        }
        if (!download)
            return Fail("Enable the build tools download in Set Up or pass --download-tools (about 240 MB).");

        Installer.CheckSpace(work);
        Directory.CreateDirectory(work);
        try
        {
            File.WriteAllText(Path.Combine(work, ".bs2-work"), "");
            string made = Installer.BuildGame(apk, work, Progress, CancellationToken.None);
            string next = Path.Combine(work, "build.stamp");
            File.WriteAllText(next, Signature(made), Encoding.ASCII);
            // A failed download or compile leaves the old pair intact. An interrupted
            // replacement cannot count as done until the last rename succeeds.
            if (File.Exists(stamp)) File.Delete(stamp);
            Installer.Publish(Path.Combine(work, "input.apk"), kept);
            Installer.Publish(made, game);
            File.Move(next, stamp);
        }
        finally { Directory.Delete(work, true); }
        Progress(100, "Ready to play");
        return 0;
    }

    static int Play(string data, string game, string stamp, bool mute)
    {
        if (!Current(game, stamp)) return Fail("The game needs a build. Select Set Up in RecompLauncher.");
        string saves = Path.Combine(data, "saves");
        Directory.CreateDirectory(saves);
        var start = new ProcessStartInfo(game, mute ? "--mute" : "");
        start.WorkingDirectory = Path.GetDirectoryName(game);
        start.UseShellExecute = false;
        start.EnvironmentVariables["BS2_PROFILE_DIR"] = saves;
        using (var child = Process.Start(start))
        {
            child.WaitForExit();
            return child.ExitCode;
        }
    }
}
