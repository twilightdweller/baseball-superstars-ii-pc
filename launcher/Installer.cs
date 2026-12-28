using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

internal static class Installer
{
    internal const string Title = "Baseball Superstars II";
    internal const string Game = "BaseballSuperstarsII.exe";
    static string Local { get { return Environment.GetEnvironmentVariable("LOCALAPPDATA"); } }
    internal static string Target { get { return Path.Combine(Local, "Programs", "BaseballSuperstarsII", Game); } }
    internal static string Saves { get { return Path.Combine(Local, "BaseballSuperstarsII"); } }

    internal static string FindGame()
    {
        string nearby = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, Game);
        foreach (string path in new[] { Target, nearby })
        {
            if (File.Exists(path) && FileVersionInfo.GetVersionInfo(path).ProductName == Title)
                return path;
        }
        return null;
    }

    static Stream Resource(string name)
    {
        return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
    }

    internal static string Hash(string path)
    {
        using (var sha = SHA256.Create())
        using (var file = File.OpenRead(path))
            return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }

    static void GetTools(string work, Action<int,string> report, CancellationToken cancel)
    {
        string[] packages;
        using (var reader = new StreamReader(Resource("packages")))
            packages = reader.ReadToEnd().Trim().Split('\n');
        long total = 0, done = 0;
        foreach (string line in packages) total += Int64.Parse(line.Trim().Split(' ')[3]);
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        string archive = Path.Combine(work, "download.zip");
        byte[] buffer = new byte[262144];
        foreach (string line in packages)
        {
            cancel.ThrowIfCancellationRequested();
            string[] fields = line.Trim().Split(' ');
            var url = new Uri(fields[1]);
            long size = Int64.Parse(fields[3]), received = 0;
            var request = (HttpWebRequest)WebRequest.Create(url);
            Uri proxy;
            if (Uri.TryCreate(Environment.GetEnvironmentVariable("HTTPS_PROXY"), UriKind.Absolute, out proxy))
                request.Proxy = new WebProxy(proxy);
            request.UserAgent = "BS2-Windows-Launcher/1.0";
            request.Timeout = request.ReadWriteTimeout = 60000;
            report(3 + (int)(done*47/total), "Connecting to " + url.Host);
            try
            {
                using (cancel.Register(request.Abort))
                using (var response = request.GetResponse())
                using (var input = response.GetResponseStream())
                using (var output = File.Create(archive))
                {
                    int count;
                    long last = -1;
                    while ((count = input.Read(buffer, 0, buffer.Length)) > 0)
                    {
                        cancel.ThrowIfCancellationRequested();
                        received += count;
                        if (received > size) throw new InvalidDataException("Unexpected download size.");
                        output.Write(buffer, 0, count);
                        long mb = (done+received)/1000000;
                        if (mb == last) continue;
                        last = mb;
                        report(3 + (int)((done+received)*47/total),
                               String.Format("Downloading tools   {0} / {1} MB", mb, total/1000000));
                    }
                }
            }
            catch (WebException e)
            {
                cancel.ThrowIfCancellationRequested();
                throw new IOException("Could not download tools from " + url.Host + ". " + e.Message, e);
            }
            // All input to the extractor comes from the hash-pinned manifest.
            if (received != size || Hash(archive) != fields[2])
                throw new InvalidDataException("Download verification failed for " + url.Host + ". Try again.");
            done += size;
            report(3 + (int)(done*47/total), "Unpacking " + Path.GetFileNameWithoutExtension(url.LocalPath).Split('-')[0]);
            ZipFile.ExtractToDirectory(archive, Path.Combine(work, fields[0]));
            File.Delete(archive);
        }
    }

    static void Build(string work, Action<int,string> report)
    {
        using (var source = new ZipArchive(Resource("source"), ZipArchiveMode.Read))
            source.ExtractToDirectory(work);
        File.WriteAllText(Path.Combine(work, @"python\python311._pth"),
                          "python311.zip\r\n.\r\n..\\tools\r\n..\\tests\r\n", Encoding.ASCII);
        var start = new ProcessStartInfo(Path.Combine(work, @"python\python.exe"), @"-B -u tools\portable_build.py");
        start.WorkingDirectory = work;
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.RedirectStandardOutput = start.RedirectStandardError = true;
        var errors = new StringBuilder();
        using (var process = new Process { StartInfo = start })
        {
            process.ErrorDataReceived += (s, e) => { if (e.Data != null) errors.AppendLine(e.Data); };
            process.Start();
            process.BeginErrorReadLine();
            string line;
            while ((line = process.StandardOutput.ReadLine()) != null)
            {
                switch (line)
                {
                    case "Running translate": report(55, "Translating game code"); break;
                    case "Running audio": report(62, "Preparing audio"); break;
                    case "Running points": report(66, "Preparing graphics"); break;
                    case "Running compile": report(72, "Compiling the game. This can take a few minutes."); break;
                    case "Running link": report(89, "Building the Windows executable"); break;
                    case "Running check": report(95, "Checking game files"); break;
                }
            }
            process.WaitForExit();
            if (process.ExitCode != 0)
                throw new InvalidOperationException("The game could not be built.\r\n" + errors.ToString().Trim());
        }
    }

    internal static string ApkProblem(string apk)
    {
        if (!File.Exists(apk)) return "The APK is missing. Choose your copy again.";
        if (Hash(apk) != BuildInfo.Apk)
            return "Unsupported APK. Choose the original matching version (SHA-256 " + BuildInfo.Apk + ").";
        return null;
    }

    internal static void CheckSpace(string root)
    {
        if (new DriveInfo(Path.GetPathRoot(root)).AvailableFreeSpace < 2000000000L)
            throw new IOException("Free at least 2 GB on the installation drive and try again.");
    }

    internal static string BuildGame(string apk, string work, Action<int,string> report, CancellationToken cancel)
    {
        File.Copy(apk, Path.Combine(work, "input.apk"));
        GetTools(work, report, cancel);
        cancel.ThrowIfCancellationRequested();
        report(52, "Preparing the local build");
        Build(work, report);
        cancel.ThrowIfCancellationRequested();
        report(98, "Installing the game");
        return Path.Combine(work, "build", "game", Game);
    }

    internal static void Publish(string made, string target)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(target));
        try
        {
            if (File.Exists(target)) File.Replace(made, target, null);
            else File.Move(made, target);
        }
        catch (IOException e)
        {
            throw new IOException("Close the running game and try again. " + e.Message, e);
        }
    }

    internal static void Install(string apk, Action<int,string> report, CancellationToken cancel)
    {
        report(1, "Checking your APK");
        string error = ApkProblem(apk);
        if (error != null) throw new InvalidDataException(error);
        CheckSpace(Local);
        string work = Path.Combine(Local, "BS2-" + Guid.NewGuid().ToString("N").Substring(0, 16));
        Directory.CreateDirectory(work);
        try
        {
            Publish(BuildGame(apk, work, report, cancel), Target);
        }
        finally
        {
            try { Directory.Delete(work, true); }
            catch (IOException) { report(99, "Close any open files and remove " + work); }
            catch (UnauthorizedAccessException) { report(99, "Temporary files remain in " + work); }
        }
        report(100, "Ready to play");
    }
}
