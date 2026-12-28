using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

internal sealed class Launcher : Form
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        if (Environment.GetEnvironmentVariable("RECOMPLAUNCHER") == "1" ||
            Array.IndexOf(args, "--prepare") >= 0 || Array.IndexOf(args, "--play") >= 0)
            return Recomp.Run(args);

        SetProcessDPIAware();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool unattended = args.Length == 2 && args[0] == "--install-only";
        try
        {
            using (var single = new Mutex(false, @"Local\BS2.Windows.Launcher"))
            {
                bool acquired;
                try { acquired = single.WaitOne(0); }
                catch (AbandonedMutexException) { acquired = true; }
                if (!acquired) throw new InvalidOperationException("The launcher is already open.");
                if (unattended)
                    Installer.Install(args[1], (p, msg) => Console.WriteLine("{0}% {1}", p, msg), CancellationToken.None);
                else
                    Application.Run(new Launcher());
            }
            return 0;
        }
        catch (Exception e)
        {
            if (unattended) Console.Error.WriteLine(e);
            else MessageBox.Show(e.Message, Installer.Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static readonly Color Navy = Color.FromArgb(16, 37, 62);
    static readonly Color Muted = Color.FromArgb(75, 93, 113);
    static readonly Color Green = Color.FromArgb(0, 112, 86);
    readonly Label heading, detail, file, tip;
    readonly Button browse, primary, back, saves, folder;
    readonly ProgressBar progress = new ProgressBar();
    readonly CheckBox shortcut = new CheckBox();
    readonly ToolTip paths = new ToolTip();
    string game, apk;
    bool setup;
    CancellationTokenSource pending;

    T Add<T>(T control, int x, int y, int w, int h) where T : Control
    {
        control.SetBounds(x, y, w, h);
        Controls.Add(control);
        return control;
    }

    Label Line(int y, int h, float size, bool strong)
    {
        return Add(new Label {
            Font = new Font("Segoe UI", size, strong ? FontStyle.Bold : FontStyle.Regular),
            ForeColor = strong ? Navy : Muted, TextAlign = ContentAlignment.MiddleLeft,
            UseMnemonic = false, AutoEllipsis = true
        }, 30, y, 550, h);
    }

    Button ActionButton(string text, int x, int y, int w, EventHandler click, bool main = false)
    {
        var button = Add(new Button {
            Text = text, BackColor = main ? Green : Color.White, ForeColor = main ? Color.White : Navy,
            Font = new Font("Segoe UI", 10, main ? FontStyle.Bold : FontStyle.Regular),
            FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand, UseMnemonic = false
        }, x, y, w, 39);
        button.FlatAppearance.BorderSize = main ? 0 : 1;
        button.FlatAppearance.BorderColor = Color.FromArgb(193, 204, 214);
        button.Click += click;
        return button;
    }

    internal Launcher()
    {
        SuspendLayout();
        Font = new Font("Segoe UI", 10);
        Text = Installer.Title + " Launcher";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(610, 404);
        DoubleBuffered = true;
        BackColor = Color.White;
        heading = Line(145, 33, 15, true);
        detail = Line(181, 29, 10, false);
        file = Line(226, 39, 10, false);
        file.Width = 431;
        file.Padding = new Padding(10, 0, 10, 0);
        file.BackColor = Color.FromArgb(241, 245, 248);
        tip = Line(273, 28, 9, false);
        browse = ActionButton("Browse...", 471, 226, 109, Browse);
        Add(progress, 30, 235, 550, 17);
        saves = ActionButton("Open saves", 30, 336, 112, (s,e) => Open(Installer.Saves));
        folder = ActionButton("Game folder", 471, 226, 109, (s,e) => Open(Path.GetDirectoryName(game)));
        back = ActionButton("Rebuild", 300, 336, 116, Back);
        primary = ActionButton("Play", 426, 336, 154, Go, true);
        Add(shortcut, 30, 334, 251, 42);
        shortcut.Text = "Create a desktop shortcut";
        shortcut.ForeColor = Navy;
        AcceptButton = primary;
        AllowDrop = true;
        DragEnter += (s,e) => {
            if (pending == null && e.Data.GetDataPresent(DataFormats.FileDrop))
                e.Effect = DragDropEffects.Copy;
        };
        DragDrop += (s,e) => {
            var list = e.Data.GetData(DataFormats.FileDrop) as string[];
            if (pending == null && list != null && list.Length == 1) SelectApk(list[0]);
        };
        FormClosing += (s,e) => {
            if (pending != null && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                if (back.Enabled) Cancel();
            }
        };
        game = Installer.FindGame();
        string nearby = Path.Combine(Application.StartupPath, "baseball-superstars-ii.apk");
        if (File.Exists(nearby)) apk = nearby;
        ShowPage(game == null);
        ResumeLayout();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        var g = e.Graphics;
        float scale = ClientSize.Width / 610f;
        g.ScaleTransform(scale, scale);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var bg = new LinearGradientBrush(new Rectangle(0, 0, 610, 122), Navy,
                   Color.FromArgb(19, 63, 80), 0f))
            g.FillRectangle(bg, 0, 0, 610, 122);
        g.SetClip(new Rectangle(0, 0, 610, 122));
        using (var chalk = new Pen(Color.FromArgb(110, 191, 231, 223), 1.5f))
        using (var turf = new SolidBrush(Color.FromArgb(26, 95, 97)))
        using (var line = new SolidBrush(Color.FromArgb(249, 178, 82)))
        using (var name = new Font("Segoe UI", 27, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var caption = new Font("Segoe UI", 12, FontStyle.Bold, GraphicsUnit.Pixel))
        {
            g.FillPie(turf, 409, 2, 220, 220, 225, 90);
            g.DrawArc(chalk, 410, 3, 218, 218, 225, 90);
            g.DrawArc(chalk, 400, -7, 238, 238, 225, 90);
            g.DrawLines(chalk, new [] { new Point(402,-5), new Point(519,112), new Point(636,-5) });
            g.DrawLines(chalk, new [] { new Point(488,81), new Point(519,50), new Point(550,81) });
            g.FillEllipse(line, 514, 76, 10, 10);
            foreach (Point p in new [] {new Point(488,81),new Point(519,50),new Point(550,81),new Point(519,112)})
                g.FillPolygon(Brushes.White, new [] { new Point(p.X-5,p.Y), new Point(p.X,p.Y-5),
                                                     new Point(p.X+5,p.Y), new Point(p.X,p.Y+5) });
            g.FillRectangle(line, 32, 35, 24, 3);
            g.DrawString("WINDOWS LAUNCHER", caption, Brushes.White, 62, 28);
            g.DrawString(Installer.Title, name, Brushes.White, 26, 51);
        }
        g.ResetClip();
        g.DrawLine(Pens.Gainsboro, 30, 309, 580, 309);
    }

    void ShowPage(bool install)
    {
        setup = install;
        heading.Text = install ? "Install the game" : "Ready to play";
        detail.Text = install ? "Choose your original APK or drop it here. It stays on your PC."
                              : "The game is installed. You can play offline.";
        file.Text = install ? (apk == null ? "No APK selected" : Path.GetFileName(apk)) : Installer.Game;
        paths.SetToolTip(file, install ? apk : game);
        tip.Text = install ? "Setup downloads 240 MB of tools and needs 2 GB of free space."
                           : "Rebuilding keeps your saves, including My League careers.";
        file.Visible = tip.Visible = primary.Visible = true;
        progress.Visible = false;
        browse.Visible = shortcut.Visible = install;
        saves.Visible = folder.Visible = !install;
        back.Visible = game != null;
        back.Enabled = true;
        back.Text = install ? "Back" : "Rebuild";
        primary.Text = install ? "Install and play" : "Play";
        primary.Enabled = !install || apk != null;
    }

    void Browse(object sender, EventArgs e)
    {
        using (var dialog = new OpenFileDialog { Filter = "Android package (*.apk)|*.apk",
                                                  Title = "Select your Baseball Superstars II APK" })
            if (dialog.ShowDialog(this) == DialogResult.OK) SelectApk(dialog.FileName);
    }

    void SelectApk(string path)
    {
        if (!File.Exists(path) || !String.Equals(Path.GetExtension(path), ".apk", StringComparison.OrdinalIgnoreCase))
        {
            MessageBox.Show(this, "Select one .apk file.", Text);
            return;
        }
        apk = path;
        ShowPage(true);
        primary.Focus();
    }

    void Back(object sender, EventArgs e)
    {
        if (pending != null) Cancel();
        else ShowPage(!setup);
    }

    void Cancel()
    {
        pending.Cancel();
        back.Enabled = false;
        detail.Text = "Canceling setup...";
    }

    void Open(string path)
    {
        try
        {
            if (Directory.Exists(path))
                Process.Start(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),
                                           "explorer.exe"), "\"" + path + "\"");
            else MessageBox.Show(this, "The save folder will appear after your first game.", Text);
        }
        catch (Exception e) { MessageBox.Show(this, e.Message, Text); }
    }

    void CreateShortcut()
    {
        var desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
        string path = Path.Combine(desktop, Installer.Title + ".lnk");
        if (File.Exists(path)) return;
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link = shell.CreateShortcut(path);
        link.TargetPath = game;
        link.WorkingDirectory = Path.GetDirectoryName(game);
        link.Save();
    }

    void Report(int value, string message)
    {
        Invoke((Action)(() => {
            progress.Value = value;
            if (!pending.IsCancellationRequested) detail.Text = message;
            if (value >= 52) back.Enabled = false;
        }));
    }

    async void Go(object sender, EventArgs e)
    {
        if (pending != null) return;
        if (setup)
        {
            pending = new CancellationTokenSource();
            primary.Visible = file.Visible = browse.Visible = shortcut.Visible = false;
            back.Text = "Cancel";
            back.Visible = true;
            heading.Text = "Installing the game";
            tip.Text = "You can play offline once setup finishes.";
            progress.Value = 0;
            progress.Visible = true;
            try
            {
                await Task.Run(() => Installer.Install(apk, Report, pending.Token));
                game = Installer.Target;
                if (shortcut.Checked)
                {
                    try { CreateShortcut(); }
                    catch (Exception ex) { MessageBox.Show(this, "Shortcut unavailable. " + ex.Message, Text); }
                }
                setup = false;
            }
            catch (OperationCanceledException) { return; }
            catch (Exception ex)
            {
                MessageBox.Show(this, ex.Message, "Setup did not finish", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            finally
            {
                pending.Dispose();
                pending = null;
                ShowPage(setup);
            }
        }
        try
        {
            Process.Start(new ProcessStartInfo(game) { WorkingDirectory = Path.GetDirectoryName(game),
                                                       UseShellExecute = false });
            Close();
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, ex.Message, "Unable to launch", MessageBoxButtons.OK, MessageBoxIcon.Error);
            game = Installer.FindGame();
            ShowPage(game == null);
        }
    }
}
