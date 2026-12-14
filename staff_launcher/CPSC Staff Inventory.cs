using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Media;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("CPSC Staff Inventory")]
[assembly: AssemblyDescription("Staff PC launcher for the CPSC Production Office Inventory system. Opens the login page in the default browser.")]
[assembly: AssemblyProduct("CPSC Production Office Inventory")]
[assembly: AssemblyCompany("CPSC Supply Office")]
[assembly: AssemblyVersion("4.1.0.0")]
[assembly: AssemblyFileVersion("4.1.0.0")]

namespace CpscStaffLauncher
{
    internal static class Program
    {
        internal const string DefaultAddress = "192.168.1.11:5027";
        internal const string AddressFileName = "server-address.txt";
        internal const string DetectedFileName = "server-detected.txt";

        // Set by Discovery once the Admin PC answers on this network. A
        // server-address.txt written by a person always takes priority.
        internal static volatile string Detected;

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        private static extern int SetCurrentProcessExplicitAppUserModelID(string appID);

        [STAThread]
        private static void Main(string[] args)
        {
            // "probe host:port" -> exit code 0 when reachable, 1 when not.
            if (args != null && args.Length == 2 && args[0].TrimStart('/', '-').Equals("probe", StringComparison.OrdinalIgnoreCase))
            {
                Environment.Exit(Net.CanReach(Net.Normalize(args[1])) ? 0 : 1);
                return;
            }

            // "url" -> finds the server, then writes the resolved login URL
            // beside the exe (self-check; no window is shown).
            if (args != null && args.Length == 1 && args[0].TrimStart('/', '-').Equals("url", StringComparison.OrdinalIgnoreCase))
            {
                string found = Discovery.FindServer();
                if (!string.IsNullOrEmpty(found))
                {
                    Detected = found;
                    WriteDetected(found);
                }
                File.WriteAllText(
                    Path.Combine(AppDir(), "resolved-url.txt"),
                    "http://" + (found ?? "") + "/login");
                return;
            }

            try { SetProcessDPIAware(); }
            catch { }
            try { SetCurrentProcessExplicitAppUserModelID("CPSC.StaffInventory"); }
            catch { }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            Palette palette = Palette.Load();
            Discovery.StartAsync();
            using (SplashForm splash = new SplashForm(palette))
                splash.ShowDialog();

            Application.Run(new MainWindow(palette));
        }

        internal static string AppDir()
        {
            return Path.GetDirectoryName(Application.ExecutablePath);
        }

        internal static string ReadManual()
        {
            return Net.Normalize(ReadTextQuiet(
                Path.Combine(AppDir(), AddressFileName)));
        }

        internal static string ReadDetected()
        {
            return Net.Normalize(ReadTextQuiet(
                Path.Combine(AppDir(), DetectedFileName)));
        }

        private static string ReadTextQuiet(string file)
        {
            try
            {
                if (File.Exists(file))
                    return File.ReadAllText(file);
            }
            catch { }
            return null;
        }

        internal static void WriteDetected(string address)
        {
            try
            {
                File.WriteAllText(
                    Path.Combine(AppDir(), DetectedFileName),
                    "# Found automatically by the staff launcher (" +
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm") + ")." +
                    Environment.NewLine +
                    "# It is re-checked at start-up and found again when it changes." +
                    Environment.NewLine + address + Environment.NewLine);
            }
            catch { }
        }

        // A hand-written server-address.txt wins; otherwise use the address
        // Discovery found (or is looking for) and fall back to the built-in
        // default only until the search finishes.
        internal static string ResolveAddress()
        {
            string manual = ReadManual();
            if (manual.Length > 0)
                return manual;
            string found = Detected;
            if (!string.IsNullOrEmpty(found))
                return found;
            return DefaultAddress;
        }

        internal static bool AutoFinding()
        {
            return ReadManual().Length == 0 && string.IsNullOrEmpty(Detected);
        }

        internal static Image LoadImageResource(string suffix)
        {
            try
            {
                Assembly asm = Assembly.GetExecutingAssembly();
                string[] names = asm.GetManifestResourceNames();
                for (int i = 0; i < names.Length; i++)
                {
                    if (!names[i].EndsWith(suffix, StringComparison.OrdinalIgnoreCase))
                        continue;
                    using (Stream st = asm.GetManifestResourceStream(names[i]))
                    {
                        if (st == null)
                            continue;
                        return Image.FromStream(st);
                    }
                }
            }
            catch { }
            return null;
        }

        internal static Stream LoadStreamResource(string suffix)
        {
            try
            {
                Assembly asm = Assembly.GetExecutingAssembly();
                string[] names = asm.GetManifestResourceNames();
                for (int i = 0; i < names.Length; i++)
                {
                    if (names[i].EndsWith(suffix, StringComparison.OrdinalIgnoreCase))
                        return asm.GetManifestResourceStream(names[i]);
                }
            }
            catch { }
            return null;
        }
    }

    internal static class Net
    {
        // Accepts "192.168.1.11:5027", "192.168.1.11",
        // "http://192.168.1.11:5027/login" or a small file with a
        // "#" comment line above the address.
        internal static string Normalize(string raw)
        {
            if (raw == null)
                return "";

            string s = "";
            string[] lines = raw.Split(new char[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.Length == 0 || line[0] == '#')
                    continue;
                s = line;
                break;
            }
            if (s.Length == 0)
                return "";

            string lower = s.ToLowerInvariant();
            if (lower.StartsWith("http://"))
                s = s.Substring(7);
            else if (lower.StartsWith("https://"))
                s = s.Substring(8);

            int slash = s.IndexOf('/');
            if (slash >= 0)
                s = s.Substring(0, slash);

            if (s.IndexOf(':') < 0 && s.Length > 0)
                s += ":5027";

            return s.Trim();
        }

        internal static void Split(string address, out string host, out int port)
        {
            host = address;
            port = 5027;
            int colon = address.LastIndexOf(':');
            if (colon > 0)
            {
                host = address.Substring(0, colon);
                int parsed;
                if (int.TryParse(address.Substring(colon + 1), out parsed))
                    port = parsed;
            }
        }

        internal static bool CanReach(string address)
        {
            string host;
            int port;
            Split(address, out host, out port);

            TcpClient client = new TcpClient();
            try
            {
                IAsyncResult ar = client.BeginConnect(host, port, null, null);
                bool ok = ar.AsyncWaitHandle.WaitOne(TimeSpan.FromMilliseconds(1200));
                if (!ok)
                    return false;
                client.EndConnect(ar);
                return true;
            }
            catch
            {
                return false;
            }
            finally
            {
                client.Close();
            }
        }

        // Short connect used by the network sweep; kept separate from
        // CanReach so the status probe stays patient.
        internal static bool PortOpen(string host, int port, int timeoutMs)
        {
            TcpClient client = new TcpClient();
            try
            {
                IAsyncResult ar = client.BeginConnect(host, port, null, null);
                bool ok = ar.AsyncWaitHandle.WaitOne(timeoutMs);
                if (!ok)
                    return false;
                client.EndConnect(ar);
                return true;
            }
            catch
            {
                return false;
            }
            finally
            {
                client.Close();
            }
        }

        // Anything answering on port 5027 is only accepted when its login
        // page says CPSC - that is the marker that keeps the sweep from
        // latching onto some other web server on the school network.
        internal static bool IsInventoryServer(string address)
        {
            string host;
            int port;
            Split(address, out host, out port);
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(
                    "http://" + host + ":" + port + "/login");
                req.Timeout = 2000;
                req.ReadWriteTimeout = 2000;
                req.Proxy = null;
                req.KeepAlive = false;
                req.AllowAutoRedirect = false;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (Stream st = resp.GetResponseStream())
                {
                    byte[] buf = new byte[8192];
                    int n = st.Read(buf, 0, buf.Length);
                    string body = Encoding.ASCII.GetString(buf, 0, n)
                        .ToUpperInvariant();
                    return body.IndexOf("CPSC", StringComparison.Ordinal) >= 0;
                }
            }
            catch
            {
                return false;
            }
        }
    }

    // Finds the Admin PC on the local network, so the staff installer never
    // asks for an address. The launcher checks its remembered address first,
    // then sweeps port 5027 across its own /24 subnets (a few seconds at
    // most) and keeps the first login page that answers. The result is stored
    // in server-detected.txt beside the exe; server-address.txt, when it
    // exists, is a hand-written override and always wins.
    internal static class Discovery
    {
        private static readonly object Gate = new object();
        private static int running;
        private static DateTime lastAttempt = DateTime.MinValue;

        internal static void StartAsync()
        {
            lock (Gate)
            {
                if (running == 1)
                    return;
                // A sweep is cheap but not free - at most one every 15 s.
                if ((DateTime.UtcNow - lastAttempt).TotalSeconds < 15)
                    return;
                lastAttempt = DateTime.UtcNow;
                running = 1;
            }
            Task.Run(delegate
            {
                try
                {
                    string found = FindServer();
                    if (!string.IsNullOrEmpty(found))
                    {
                        Program.Detected = found;
                        Program.WriteDetected(found);
                    }
                }
                catch { }
                finally
                {
                    lock (Gate) { running = 0; }
                }
            });
        }

        internal static string FindServer()
        {
            string cached = Program.ReadDetected();
            if (cached.Length > 0 && Net.IsInventoryServer(cached))
                return cached;

            string hit = null;
            object hitLock = new object();
            List<string> hosts = SubnetHosts();
            Parallel.ForEach(hosts,
                new ParallelOptions { MaxDegreeOfParallelism = 64 },
                delegate(string host, ParallelLoopState state)
                {
                    if (state.ShouldExitCurrentIteration)
                        return;
                    if (!Net.PortOpen(host, 5027, 250))
                        return;
                    string address = host + ":5027";
                    if (!Net.IsInventoryServer(address))
                        return;
                    lock (hitLock)
                    {
                        if (hit == null)
                            hit = address;
                    }
                    state.Stop();
                });
            return hit;
        }

        // Own addresses first (the system may run on this very PC), then
        // every host of every direct IPv4 subnet that is up.
        private static List<string> SubnetHosts()
        {
            List<string> hosts = new List<string>();
            HashSet<string> seen = new HashSet<string>();
            List<byte[]> networks = new List<byte[]>();
            List<string> own = new List<string>();
            try
            {
                NetworkInterface[] nics = NetworkInterface.GetAllNetworkInterfaces();
                for (int i = 0; i < nics.Length; i++)
                {
                    NetworkInterface nic = nics[i];
                    if (nic.OperationalStatus != OperationalStatus.Up)
                        continue;
                    if (nic.NetworkInterfaceType == NetworkInterfaceType.Loopback)
                        continue;
                    IPInterfaceProperties props = nic.GetIPProperties();
                    foreach (UnicastIPAddressInformation ua in props.UnicastAddresses)
                    {
                        IPAddress ip = ua.Address;
                        if (ip.AddressFamily != AddressFamily.InterNetwork)
                            continue;
                        byte[] b = ip.GetAddressBytes();
                        if (b[0] == 169 && b[1] == 254)
                            continue;
                        string ownIp = b[0] + "." + b[1] + "." + b[2] + "." +
                            b[3];
                        if (seen.Add("own:" + ownIp))
                            own.Add(ownIp);
                        bool dup = false;
                        for (int j = 0; j < networks.Count; j++)
                        {
                            byte[] net = networks[j];
                            if (net[0] == b[0] && net[1] == b[1] &&
                                net[2] == b[2])
                            {
                                dup = true;
                                break;
                            }
                        }
                        if (!dup)
                            networks.Add(new byte[] { b[0], b[1], b[2] });
                    }
                }
            }
            catch { }

            for (int i = 0; i < own.Count; i++)
                if (seen.Add("host:" + own[i]))
                    hosts.Add(own[i]);
            for (int n = 0; n < networks.Count; n++)
            {
                byte[] net = networks[n];
                for (int h = 1; h <= 254; h++)
                {
                    string ip = net[0] + "." + net[1] + "." + net[2] + "." + h;
                    if (seen.Add("host:" + ip))
                        hosts.Add(ip);
                }
            }
            return hosts;
        }
    }

    // Colours for the window and the splash. Dark is the default so the
    // staff launcher matches the admin launcher and the splash; the toggle in
    // the header switches everything and the choice is remembered per user.
    internal sealed class Palette
    {
        internal string Name;
        internal bool IsDark = true;

        internal Color Bg, Card, CardHover, Border, AccentLine, Navy, UrlHover,
            Deep, Ink, Muted, MutedHover, Divider;
        internal Color Green, GreenBg, Red, RedBg, Amber, AmberBg;
        internal Color IconCard, IconCardHover, IconStrokeHover;
        internal Color BadgeBg, BadgeBgHover, BadgeBorder, BadgeFg, BadgeFgHover;
        internal Color CloseBorder, CloseBorderHover, CloseHover, ClosePressed;
        internal Color ToggleTrack, ToggleKnob, ToggleText;

        internal Color SplashTop, SplashBot, SplashGlow, SplashMint, SplashCaption,
            SplashName, SplashSub, SplashDivider, SplashFade;

        private static Color C(int r, int g, int b)
        {
            return Color.FromArgb(r, g, b);
        }

        internal static string FilePath()
        {
            return Path.Combine(
                Path.Combine(Environment.GetFolderPath(
                    Environment.SpecialFolder.LocalApplicationData),
                    "CPSC Inventory"),
                "launcher-theme.txt");
        }

        internal static Palette Load()
        {
            string name = "";
            try
            {
                string file = FilePath();
                if (File.Exists(file))
                    name = File.ReadAllText(file).Trim().ToLowerInvariant();
            }
            catch { }
            return name == "light" ? Light() : Dark();
        }

        internal void Save()
        {
            try
            {
                string file = FilePath();
                string dir = Path.GetDirectoryName(file);
                if (!Directory.Exists(dir))
                    Directory.CreateDirectory(dir);
                File.WriteAllText(file, Name);
            }
            catch { }
        }

        internal static Palette Dark()
        {
            Palette p = new Palette();
            p.Name = "dark";
            p.IsDark = true;
            p.Bg = C(0x0B, 0x15, 0x20);
            p.Card = C(0x10, 0x1E, 0x2A);
            p.CardHover = C(0x14, 0x28, 0x3A);
            p.Border = C(0x22, 0x38, 0x4A);
            p.AccentLine = C(0x6F, 0xC6, 0xEB);
            p.Navy = C(0x7C, 0xC4, 0xEA);
            p.UrlHover = C(0xA9, 0xDC, 0xF7);
            p.Deep = C(0xEE, 0xF5, 0xFB);
            p.Ink = C(0xDB, 0xE6, 0xF0);
            p.Muted = C(0x8E, 0xA6, 0xB8);
            p.MutedHover = C(0xC7, 0xD8, 0xE5);
            p.Divider = C(0x1B, 0x30, 0x42);
            p.Green = C(0x58, 0xC4, 0x7E);
            p.GreenBg = C(0x12, 0x34, 0x20);
            p.Red = C(0xEF, 0x8A, 0x80);
            p.RedBg = C(0x36, 0x17, 0x15);
            p.Amber = C(0xDF, 0xAA, 0x5C);
            p.AmberBg = C(0x33, 0x26, 0x0F);
            p.IconCard = C(0x13, 0x29, 0x3A);
            p.IconCardHover = C(0x17, 0x37, 0x4D);
            p.IconStrokeHover = C(0x2A, 0xA8, 0xDD);
            p.BadgeBg = C(0x12, 0x3A, 0x55);
            p.BadgeBgHover = C(0x17, 0x49, 0x6A);
            p.BadgeBorder = C(0x1D, 0x53, 0x7A);
            p.BadgeFg = C(0x9F, 0xD9, 0xF1);
            p.BadgeFgHover = C(0xC9, 0xEC, 0xFF);
            p.CloseBorder = C(0x5A, 0x2B, 0x28);
            p.CloseBorderHover = C(0x7A, 0x3A, 0x36);
            p.CloseHover = C(0x33, 0x17, 0x15);
            p.ClosePressed = C(0x3F, 0x1D, 0x1A);
            p.ToggleTrack = C(0x16, 0x30, 0x3F);
            p.ToggleKnob = C(0xDC, 0xEB, 0xF6);
            p.ToggleText = C(0x9F, 0xC0, 0xD6);
            p.SplashTop = C(0x05, 0x15, 0x0D);
            p.SplashBot = C(0x0C, 0x3A, 0x24);
            p.SplashGlow = C(0x1E, 0x7B, 0x3C);
            p.SplashMint = C(0x6E, 0xE7, 0xA8);
            p.SplashCaption = C(0x53, 0x93, 0x71);
            p.SplashName = Color.White;
            p.SplashSub = C(0x6E, 0xE7, 0xA8);
            p.SplashDivider = C(0x6E, 0xE7, 0xA8);
            p.SplashFade = Color.Black;
            return p;
        }

        internal static Palette Light()
        {
            Palette p = new Palette();
            p.Name = "light";
            p.IsDark = false;
            p.Bg = C(0xF4, 0xF9, 0xFC);
            p.Card = Color.White;
            p.CardHover = C(0xEF, 0xF8, 0xFF);
            p.Border = C(0xDB, 0xE7, 0xEF);
            p.AccentLine = C(0x6F, 0xC6, 0xEB);
            p.Navy = C(0x0D, 0x47, 0xA1);
            p.UrlHover = C(0x0B, 0x63, 0xB8);
            p.Deep = C(0x12, 0x31, 0x4D);
            p.Ink = C(0x1D, 0x2A, 0x35);
            p.Muted = C(0x5F, 0x74, 0x88);
            p.MutedHover = C(0x3F, 0x5A, 0x72);
            p.Divider = C(0xE2, 0xEC, 0xF3);
            p.Green = C(0x1E, 0x7B, 0x3C);
            p.GreenBg = C(0xE7, 0xF5, 0xEC);
            p.Red = C(0xB3, 0x26, 0x1E);
            p.RedBg = C(0xFB, 0xE9, 0xE7);
            p.Amber = C(0xA8, 0x66, 0x1A);
            p.AmberBg = C(0xFD, 0xF1, 0xDE);
            p.IconCard = C(0xEA, 0xF6, 0xFD);
            p.IconCardHover = C(0xD3, 0xEE, 0xFC);
            p.IconStrokeHover = C(0x2A, 0xA8, 0xDD);
            p.BadgeBg = C(0xE1, 0xF3, 0xFE);
            p.BadgeBgHover = C(0xC4, 0xE8, 0xFA);
            p.BadgeBorder = C(0xBF, 0xE3, 0xF7);
            p.BadgeFg = C(0x0D, 0x47, 0xA1);
            p.BadgeFgHover = C(0x0B, 0x3F, 0x8F);
            p.CloseBorder = C(0xE7, 0xB4, 0xB2);
            p.CloseBorderHover = C(0xD9, 0x8F, 0x8A);
            p.CloseHover = C(0xFD, 0xEE, 0xEE);
            p.ClosePressed = C(0xF8, 0xDE, 0xDB);
            p.ToggleTrack = C(0xE2, 0xEE, 0xF7);
            p.ToggleKnob = Color.White;
            p.ToggleText = C(0x5F, 0x74, 0x88);
            p.SplashTop = C(0xF6, 0xFB, 0xF8);
            p.SplashBot = C(0xC9, 0xE8, 0xD8);
            p.SplashGlow = C(0x8C, 0xCD, 0xAA);
            p.SplashMint = C(0x2E, 0x9E, 0x62);
            p.SplashCaption = C(0x6C, 0x8D, 0x7B);
            p.SplashName = C(0x12, 0x3A, 0x27);
            p.SplashSub = C(0x1B, 0x5E, 0x20);
            p.SplashDivider = C(0x1B, 0x5E, 0x20);
            p.SplashFade = Color.White;
            return p;
        }
    }

    // Borderless green splash shown while the launcher starts: a rotating
    // arc loader, a CPSC medallion reveal with a soft chime, then the
    // system name. Same 3.2 s timeline as the admin launcher splash.
    internal sealed class SplashForm : Form
    {
        private const int DesignW = 620;
        private const int DesignH = 400;
        private const int TotalMs = 3200;

        private readonly Palette pal;
        private Color Mint;
        private Color Caption;

        private float s = 1f;
        private Stopwatch clock;
        private Timer timer;
        private Image medallion;
        private SoundPlayer player;
        private Stream wavStream;
        private Font fName;
        private Font fSub;
        private Font fCaption;
        private bool chimed;

        internal SplashForm(Palette palette)
        {
            pal = palette;
            Mint = pal.SplashMint;
            Caption = pal.SplashCaption;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            BackColor = pal.SplashTop;
            AutoScaleMode = AutoScaleMode.None;
            DoubleBuffered = true;
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.UserPaint |
                     ControlStyles.OptimizedDoubleBuffer, true);

            using (Graphics g = CreateGraphics())
                s = Math.Max(1f, g.DpiX / 96f);

            ClientSize = new Size(Px(DesignW), Px(DesignH));
            Rectangle wa = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(
                Math.Max(0, wa.Left + (wa.Width - Width) / 2),
                Math.Max(0, wa.Top + (wa.Height - Height) / 3));

            fName = new Font("Segoe UI Semibold", 14.5F);
            fSub = new Font("Segoe UI", 8.5F, FontStyle.Bold);
            fCaption = new Font("Segoe UI", 7.5F, FontStyle.Bold);

            medallion = Program.LoadImageResource("splash_logo.png");
            wavStream = Program.LoadStreamResource("splash_chime.wav");
            if (wavStream != null)
                player = new SoundPlayer(wavStream);

            clock = Stopwatch.StartNew();
            timer = new Timer();
            timer.Interval = 25;
            timer.Tick += delegate
            {
                if (!chimed && clock.ElapsedMilliseconds >= 1230)
                {
                    chimed = true;
                    try { if (player != null) player.Play(); }
                    catch { }
                }
                if (clock.ElapsedMilliseconds >= TotalMs + 60)
                {
                    timer.Stop();
                    Close();
                    return;
                }
                Invalidate();
            };
            timer.Start();
        }

        private int Px(int logical) { return (int)Math.Round(logical * s); }
        private float Fx(float logical) { return logical * s; }

        private static float Seg(long t, int a, int b)
        {
            if (t <= a) return 0f;
            if (t >= b) return 1f;
            return (float)(t - a) / (b - a);
        }

        private static float EaseOutCubic(float x)
        {
            float inv = 1f - x;
            return 1f - inv * inv * inv;
        }

        private static float EaseOutBack(float x)
        {
            const float c1 = 1.70158f;
            const float c3 = c1 + 1f;
            float p = x - 1f;
            return 1f + c3 * p * p * p + c1 * p * p;
        }

        private static Color WithAlpha(Color c, float opacity)
        {
            int a = (int)Math.Round(255 * Math.Max(0f, Math.Min(1f, opacity)));
            return Color.FromArgb(a, c);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            long t = clock.ElapsedMilliseconds;
            int w = ClientSize.Width;
            int h = ClientSize.Height;
            float cx = w / 2f;
            float cy = Fx(158);

            // Background: deep green vertical gradient + soft centre glow.
            using (LinearGradientBrush bg = new LinearGradientBrush(
                new Rectangle(0, 0, w, h),
                pal.SplashTop,
                pal.SplashBot,
                LinearGradientMode.Vertical))
                g.FillRectangle(bg, 0, 0, w, h);

            float glowR = Fx(250);
            using (GraphicsPath gp = new GraphicsPath())
            {
                gp.AddEllipse(cx - glowR, cy - glowR, glowR * 2, glowR * 2);
                using (PathGradientBrush pg = new PathGradientBrush(gp))
                {
                    pg.CenterColor = Color.FromArgb(46, pal.SplashGlow);
                    pg.SurroundColors = new Color[] { Color.FromArgb(0, pal.SplashGlow) };
                    g.FillPath(pg, gp);
                }
            }

            float intro = Seg(t, 0, 220);
            float outro = Seg(t, 2900, 3200);
            float loadFade = 1f - Seg(t, 1180, 1380);

            // Orbiting particles (loader phase).
            for (int i = 0; i < 10; i++)
            {
                float phase = i * 0.6283f + t * 0.00055f * (1 + (i % 3) * 0.4f);
                float rr = Fx(74 + (i % 5) * 11);
                float px = cx + (float)Math.Cos(phase) * rr;
                float py = cy + (float)Math.Sin(phase) * rr * 0.62f;
                float ps = Fx(1.6f + (i % 3) * 0.5f);
                using (SolidBrush b = new SolidBrush(Color.FromArgb((int)(90 * loadFade), Mint)))
                    g.FillEllipse(b, px - ps, py - ps, ps * 2, ps * 2);
            }

            // Rotating arc ring that contracts into the logo.
            float contract = Seg(t, 1180, 1400);
            if (contract < 1f)
            {
                float ringR = Fx(104) * (1f - contract);
                RectangleF rect = new RectangleF(cx - ringR, cy - ringR, ringR * 2, ringR * 2);
                float[] speeds = new float[] { 1.15f, -0.8f, 0.55f };
                float[] sweeps = new float[] { 96f, 58f, 38f };
                int[] alphas = new int[] { 235, 150, 85 };
                for (int i = 0; i < 3; i++)
                {
                    float start = (t / 1000f) * speeds[i] * 360f + i * 133f;
                    using (Pen pen = new Pen(Color.FromArgb(alphas[i], Mint), Fx(2.6f)))
                    {
                        pen.StartCap = LineCap.Round;
                        pen.EndCap = LineCap.Round;
                        g.DrawArc(pen, rect, start, sweeps[i]);
                    }
                }
                float pulse = Fx(4) + Fx(1.6f) * (float)Math.Sin(t / 180.0);
                using (SolidBrush b = new SolidBrush(Color.FromArgb((int)(200 * loadFade), Mint)))
                    g.FillEllipse(b, cx - pulse, cy - pulse, pulse * 2, pulse * 2);

                float capOp = Math.Min(Seg(t, 90, 420), loadFade);
                DrawSpaced(g, "STARTING THE STAFF LAUNCHER", fCaption, Caption, capOp,
                    cx, h - Fx(28), Fx(2.2f), true);            }

            // Flare ring right at the reveal.
            float flare = Seg(t, 1220, 1720);
            if (flare > 0f && flare < 1f)
            {
                float fr = Fx(56) + Fx(96) * EaseOutCubic(flare);
                using (Pen pen = new Pen(WithAlpha(Color.White, 0.34f * (1f - flare)), Fx(1.3f)))
                    g.DrawEllipse(pen, cx - fr, cy - fr, fr * 2, fr * 2);
            }

            // Medallion reveal with a slight overshoot.
            float reveal = Seg(t, 1200, 1650);
            if (reveal > 0f)
            {
                // Soft halo behind the logo.
                float haloR = Fx(150) * (0.7f + 0.3f * EaseOutCubic(reveal));
                using (GraphicsPath hp = new GraphicsPath())
                {
                    hp.AddEllipse(cx - haloR, cy - haloR, haloR * 2, haloR * 2);
                    using (PathGradientBrush hb = new PathGradientBrush(hp))
                    {
                        hb.CenterColor = Color.FromArgb((int)(28 * Math.Min(1f, reveal)), Color.White);
                        hb.SurroundColors = new Color[] { Color.FromArgb(0, Color.White) };
                        g.FillPath(hb, hp);
                    }
                }

                float scale = 0.55f + 0.45f * EaseOutBack(reveal);
                float d = Fx(196) * scale;
                float op = Math.Min(1f, Seg(t, 1200, 1360));

                RectangleF box = new RectangleF(cx - d / 2f, cy - d / 2f, d, d);
                if (medallion != null)
                {
                    using (ImageAttributes ia = new ImageAttributes())
                    {
                        ColorMatrix cm = new ColorMatrix();
                        cm.Matrix33 = op;
                        ia.SetColorMatrix(cm);
                        Rectangle boxI = new Rectangle((int)box.X, (int)box.Y,
                            (int)box.Width, (int)box.Height);
                        g.DrawImage(medallion, boxI, 0f, 0f,
                            (float)medallion.Width, (float)medallion.Height,
                            GraphicsUnit.Pixel, ia);
                    }
                }
                else
                {
                    using (SolidBrush b = new SolidBrush(WithAlpha(Color.White, op)))
                        g.FillEllipse(b, box);
                }

                // Soft sheen sweep across the medallion.
                float sheen = Seg(t, 2250, 2750);
                if (sheen > 0f && sheen < 1f)
                {
                    GraphicsState st = g.Save();
                    using (GraphicsPath clip = new GraphicsPath())
                    {
                        clip.AddEllipse(box);
                        g.SetClip(clip);
                        float bandW = Fx(46);
                        float bx = box.Left - bandW + (box.Width + bandW * 2) * sheen;
                        using (LinearGradientBrush sb = new LinearGradientBrush(
                            new RectangleF(bx, box.Top - Fx(40), bandW, box.Height + Fx(80)),
                            Color.FromArgb(0, 255, 255, 255),
                            Color.FromArgb(0, 255, 255, 255),
                            LinearGradientMode.Horizontal))
                        {
                            ColorBlend cb = new ColorBlend(3);
                            cb.Colors = new Color[] {
                                Color.FromArgb(0, 255, 255, 255),
                                Color.FromArgb(120, 255, 255, 255),
                                Color.FromArgb(0, 255, 255, 255) };
                            cb.Positions = new float[] { 0f, 0.5f, 1f };
                            sb.InterpolationColors = cb;
                            g.FillRectangle(sb, bx, box.Top - Fx(40), bandW, box.Height + Fx(80));
                        }
                    }
                    g.Restore(st);
                }
            }

            // System name and role line.
            float nameIn = Seg(t, 1650, 2080);
            if (nameIn > 0f)
            {
                float rise = Fx(10) * (1f - EaseOutCubic(nameIn));
                DrawSpaced(g, "CPSC PRODUCTION OFFICE INVENTORY", fName, pal.SplashName, nameIn,
                    cx, Fx(268) + rise, Fx(0.6f), true);
            }
            float subIn = Seg(t, 1920, 2320);
            if (subIn > 0f)
            {
                float rise = Fx(8) * (1f - EaseOutCubic(subIn));
                DrawSpaced(g, "STAFF PC LAUNCHER", fSub, pal.SplashSub, subIn * 0.95f,
                    cx, Fx(299) + rise, Fx(3.4f), true);
                using (Pen pen = new Pen(WithAlpha(pal.SplashDivider, 0.45f * subIn), Math.Max(1f, Fx(1.3f))))
                {
                    float half = Fx(26);
                    g.DrawLine(pen, cx - half, Fx(287) + rise, cx + half, Fx(287) + rise);
                }
            }

            // Fade in from the splash colour and out to it at the end.
            float black = Math.Max(1f - intro, outro);
            if (black > 0f)
            {
                using (SolidBrush b = new SolidBrush(Color.FromArgb((int)(255 * black), pal.SplashFade)))
                    g.FillRectangle(b, 0, 0, w, h);
            }
        }

        private void DrawSpaced(Graphics g, string text, Font f, Color color, float opacity,
                                float cx, float y, float spacing, bool center)
        {
            if (opacity <= 0.004f)
                return;
            color = Color.FromArgb((int)Math.Round(255 * Math.Min(1f, opacity)), color);
            float total = 0f;
            for (int i = 0; i < text.Length; i++)
            {
                string ch = text.Substring(i, 1);
                total += TextRenderer.MeasureText(g, ch, f, new Size(int.MaxValue, int.MaxValue),
                    TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix).Width + spacing;
            }
            total -= spacing;

            float x = center ? cx - total / 2f : cx;
            for (int i = 0; i < text.Length; i++)
            {
                string ch = text.Substring(i, 1);
                TextRenderer.DrawText(g, ch, f, new Point((int)Math.Round(x), (int)Math.Round(y)),
                    color, TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix |
                    TextFormatFlags.SingleLine);
                x += TextRenderer.MeasureText(g, ch, f, new Size(int.MaxValue, int.MaxValue),
                    TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix).Width + spacing;
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                if (timer != null) timer.Dispose();
                if (player != null) player.Dispose();
                if (wavStream != null) wavStream.Dispose();
                if (medallion != null) medallion.Dispose();
                if (fName != null) fName.Dispose();
                if (fSub != null) fSub.Dispose();
                if (fCaption != null) fCaption.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    // Custom-painted window that mirrors the admin launcher: same palette,
    // Georgia title, status dot + capsule chip, divider, hover cards with
    // icon circles and "Open Inventory >" pills, and one centered pill button.
    internal sealed class MainWindow : Form
    {
        private Palette pal;
        private Color Bg, Card, CardHover, Border, AccentLine, Navy, UrlHover,
            Deep, Ink, Muted, MutedHover, Divider;
        private Color Green, GreenBg, Red, RedBg, Amber, AmberBg;
        private Color IconCard, IconCardHover, IconStrokeHover;
        private Color BadgeBg, BadgeBgHover, BadgeBorder, BadgeFg, BadgeFgHover;
        private Color CloseBorder, CloseBorderHover, CloseHover, ClosePressed;
        private Color ToggleTrack, ToggleKnob, ToggleText;

        private const int DesignWidth = 720;
        private const int DesignHeight = 484;
        private const float DesignCardH = 101.5f;

        private float s = 1f;

        private Font fEyebrow;
        private Font fTitle;
        private Font fStatus;
        private Font fChip;
        private Font fCardEyebrow;
        private Font fUrl;
        private Font fUrlHover;
        private Font fHelp;
        private Font fBadge;
        private Font fClose;

        private Timer statusTimer;
        private bool probing;
        private bool reachable;
        private bool firstProbeDone;

        private int hoverCard;          // 0 none, 1 login, 2 address file
        private bool hoverClose;
        private bool pressClose;
        private bool hoverToggle;

        private RectangleF card1Rect;
        private RectangleF card2Rect;
        private RectangleF closeRect;
        private RectangleF toggleRect;

        internal MainWindow(Palette palette)
        {
            pal = palette;
            ApplyPalette();
            Text = "CPSC Staff Inventory";
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            MinimizeBox = true;
            StartPosition = FormStartPosition.Manual;
            BackColor = Bg;
            AutoScaleMode = AutoScaleMode.None;
            DoubleBuffered = true;
            SetStyle(ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.UserPaint |
                     ControlStyles.OptimizedDoubleBuffer, true);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch { }

            using (Graphics g = CreateGraphics())
                s = Math.Max(1f, g.DpiX / 96f);

            fEyebrow = new Font("Segoe UI", 8F, FontStyle.Bold);
            fTitle = new Font("Georgia", 21F, FontStyle.Bold);
            fStatus = new Font("Segoe UI", 11F);
            fChip = new Font("Segoe UI", 8F, FontStyle.Bold);
            fCardEyebrow = new Font("Segoe UI", 8F, FontStyle.Bold);
            fUrl = new Font("Consolas", 13F, FontStyle.Bold);
            fUrlHover = new Font("Consolas", 13F, FontStyle.Bold | FontStyle.Underline);
            fHelp = new Font("Segoe UI", 9F);
            fBadge = new Font("Segoe UI", 9F, FontStyle.Bold);
            fClose = new Font("Segoe UI", 11F, FontStyle.Bold);

            ClientSize = new Size(Px(DesignWidth), Px(DesignHeight));
            Rectangle wa = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(
                Math.Max(0, wa.Left + (wa.Width - Width) / 2),
                Math.Max(0, wa.Top + (wa.Height - Height) / 3));

            Shown += delegate { RefreshStatus(); };
            statusTimer = new Timer();
            statusTimer.Interval = 5000;
            statusTimer.Tick += delegate { RefreshStatus(); };
            statusTimer.Start();
        }

        private int Px(int logical)
        {
            return (int)Math.Round(logical * s);
        }

        private float Fx(float logical)
        {
            return logical * s;
        }

        private void ApplyPalette()
        {
            Bg = pal.Bg; Card = pal.Card; CardHover = pal.CardHover;
            Border = pal.Border; AccentLine = pal.AccentLine; Navy = pal.Navy;
            UrlHover = pal.UrlHover; Deep = pal.Deep; Ink = pal.Ink;
            Muted = pal.Muted; MutedHover = pal.MutedHover; Divider = pal.Divider;
            Green = pal.Green; GreenBg = pal.GreenBg;
            Red = pal.Red; RedBg = pal.RedBg;
            Amber = pal.Amber; AmberBg = pal.AmberBg;
            IconCard = pal.IconCard; IconCardHover = pal.IconCardHover;
            IconStrokeHover = pal.IconStrokeHover;
            BadgeBg = pal.BadgeBg; BadgeBgHover = pal.BadgeBgHover;
            BadgeBorder = pal.BadgeBorder; BadgeFg = pal.BadgeFg;
            BadgeFgHover = pal.BadgeFgHover;
            CloseBorder = pal.CloseBorder; CloseBorderHover = pal.CloseBorderHover;
            CloseHover = pal.CloseHover; ClosePressed = pal.ClosePressed;
            ToggleTrack = pal.ToggleTrack; ToggleKnob = pal.ToggleKnob;
            ToggleText = pal.ToggleText;
        }

        private void ToggleTheme()
        {
            pal = pal.IsDark ? Palette.Light() : Palette.Dark();
            pal.Save();
            ApplyPalette();
            BackColor = Bg;
            Invalidate();
        }

        // ---- painting ------------------------------------------------------

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            g.Clear(Bg);

            float x = (float)Math.Round(Fx(36));
            float w = (float)(ClientSize.Width - 2 * Math.Round(Fx(36)));
            float y = Fx(28);

            // Header row: eyebrow on the left, theme toggle on the right.
            int hEyebrow = TextH(g, "STAFF ACCESS", fEyebrow);
            TextNoPad(g, "STAFF ACCESS", fEyebrow, Navy, x, y + Fx(3));
            DrawToggle(g, x, y, w, hEyebrow);

            // Title and status row use the admin launcher's exact rhythm.
            y = Fx(55);
            TextNoPad(g, "CPSC Production Office Inventory", fTitle, Deep, x, y);

            y = Fx(105);
            string statusText = StatusText();
            string chipText = ChipText();
            Color chipFg = ChipForeColor();
            Color chipBg = ChipBackColor();
            Color dotColor = chipFg;

            int hStatus = TextH(g, statusText, fStatus);
            float dotD = Fx(12);
            float rowH = Math.Max(hStatus, dotD);
            float dotCx = x + Fx(1) + dotD / 2f;
            float rowCy = y + rowH / 2f;

            using (SolidBrush b = new SolidBrush(dotColor))
                g.FillEllipse(b, dotCx - dotD / 2f, rowCy - dotD / 2f, dotD, dotD);

            float textX = x + Fx(1) + dotD + Fx(9);
            TextNoPad(g, statusText, fStatus, Ink, textX, rowCy - hStatus / 2f);

            int chipW = TextW(g, chipText, fChip);
            float chipH = Fx(23);
            float chipX = x + w - (chipW + Fx(20));
            RectangleF chipRect = new RectangleF(chipX, rowCy - chipH / 2f,
                chipW + Fx(20), chipH);
            using (GraphicsPath p = RoundRect(chipRect, chipH / 2f))
            {
                using (SolidBrush b = new SolidBrush(chipBg))
                    g.FillPath(b, p);
            }
            TextCentered(g, chipText, fChip, chipFg, chipRect);

            // Crisp one-pixel divider, exactly like the admin window.
            int dividerY = (int)Math.Round(Fx(148));
            SmoothingMode mode = g.SmoothingMode;
            g.SmoothingMode = SmoothingMode.None;
            using (SolidBrush b = new SolidBrush(Divider))
                g.FillRectangle(b, x, dividerY, w, 1);
            g.SmoothingMode = mode;

            float cardH = Fx(DesignCardH);
            card1Rect = new RectangleF(x, (float)Math.Round(Fx(167)), w, cardH);
            DrawCard(g, card1Rect, 1, "LOGIN PAGE",
                "http://" + Program.ResolveAddress() + "/login",
                "Click this card to open the inventory in this PC's browser.",
                "Open Inventory", "pc");

            card2Rect = new RectangleF(x, (float)Math.Round(Fx(280.5f)), w, cardH);
            DrawCard(g, card2Rect, 2, "SERVER ADDRESS FILE",
                Program.AddressFileName,
                "Creates or opens the file to pin the Admin PC address by hand.",
                "Edit", "file");

            // Footer pill sits on the same bottom margin as the admin window.
            float closeW = Fx(180);
            float closeH = Fx(46);
            closeRect = new RectangleF(x + (w - closeW) / 2f,
                ClientSize.Height - Fx(28) - closeH, closeW, closeH);
            DrawClose(g, closeRect);
        }

        private void DrawToggle(Graphics g, float x, float y, float w, int eyebrowH)
        {
            toggleRect = new RectangleF(x + w - Fx(118), y, Fx(118), Fx(24));
            bool dark = pal.IsDark;

            float trackW = Fx(44);
            float trackH = Fx(22);
            float trackX = toggleRect.Right - trackW;
            float trackY = toggleRect.Y + Fx(1);

            string label = dark ? "DARK" : "LIGHT";
            int labelW = TextW(g, label, fEyebrow);
            TextNoPad(g, label, fEyebrow, ToggleText,
                trackX - Fx(6) - labelW, toggleRect.Y + (toggleRect.Height - eyebrowH) / 2f);

            using (GraphicsPath p = RoundRect(
                new RectangleF(trackX, trackY, trackW, trackH), trackH / 2f))
            {
                using (SolidBrush b = new SolidBrush(ToggleTrack))
                    g.FillPath(b, p);
                using (Pen pen = new Pen(Border, 1f))
                    g.DrawPath(pen, p);
            }

            float kd = Fx(17);
            float ky = trackY + Fx(2);
            float kx = dark ? trackX + trackW - Fx(2) - kd : trackX + Fx(2);
            using (SolidBrush b = new SolidBrush(ToggleKnob))
                g.FillEllipse(b, kx, ky, kd, kd);
            using (Pen pen = new Pen(Border, 1f))
                g.DrawEllipse(pen, kx, ky, kd, kd);
        }

        private string StatusText()
        {
            if (!firstProbeDone)
                return "Checking the server ...";
            if (reachable)
                return "Server is reachable - the system is running.";
            if (Program.AutoFinding())
                return "Finding the Admin PC on this network ...";
            return "Server not reachable - check the Admin PC.";
        }

        private string ChipText()
        {
            if (!firstProbeDone)
                return "CHECKING";
            if (reachable)
                return "ONLINE";
            return Program.AutoFinding() ? "SEARCHING" : "OFFLINE";
        }

        private Color ChipForeColor()
        {
            if (!firstProbeDone)
                return Amber;
            if (reachable)
                return Green;
            return Program.AutoFinding() ? Amber : Red;
        }

        private Color ChipBackColor()
        {
            if (!firstProbeDone)
                return AmberBg;
            if (reachable)
                return GreenBg;
            return Program.AutoFinding() ? AmberBg : RedBg;
        }

        private void DrawCard(Graphics g, RectangleF r, int which, string eyebrow,
                              string url, string help, string badge, string iconKind)
        {
            bool on = hoverCard == which;

            // Square corners, like the admin launcher's cards.
            using (SolidBrush b = new SolidBrush(on ? CardHover : Card))
                g.FillRectangle(b, r);
            // One-pixel border without anti-aliasing, so it stays as crisp as
            // the admin window's Tk border at every DPI.
            SmoothingMode mode = g.SmoothingMode;
            g.SmoothingMode = SmoothingMode.None;
            using (SolidBrush pen = new SolidBrush(on ? AccentLine : Border))
            {
                g.FillRectangle(pen, r.X, r.Y, r.Width, 1);
                g.FillRectangle(pen, r.X, r.Bottom - 1, r.Width, 1);
                g.FillRectangle(pen, r.X, r.Y, 1, r.Height);
                g.FillRectangle(pen, r.Right - 1, r.Y, 1, r.Height);
            }
            g.SmoothingMode = mode;

            // Icon circle, vertically centred in the card.
            float d = Fx(50);
            float iconX = r.X + Fx(19);
            float iconY = r.Y + (r.Height - d) / 2f;
            using (SolidBrush b = new SolidBrush(on ? IconCardHover : IconCard))
                g.FillEllipse(b, iconX, iconY, d, d);
            DrawIcon(g, iconKind, iconX, iconY, d,
                on ? IconStrokeHover : Navy);

            float colX = r.X + Fx(83);
            TextNoPad(g, eyebrow, fCardEyebrow, on ? Navy : Muted, colX, r.Y + Fx(16));
            TextNoPad(g, url, on && which == 1 ? fUrlHover : fUrl,
                      on && which == 1 ? UrlHover : Navy,
                      colX, r.Y + Fx(37));
            TextNoPad(g, help, fHelp, on ? MutedHover : Muted, colX, r.Y + Fx(65));

            DrawBadge(g, r, badge, on);
        }

        private void DrawBadge(Graphics g, RectangleF card, string text, bool on)
        {
            int tw = TextW(g, text, fBadge);
            float h = Fx(27);
            float chev = Fx(11);
            float padX = Fx(13);
            float w = tw + padX * 2 + chev;
            RectangleF r = new RectangleF(card.Right - Fx(19) - w,
                card.Y + (card.Height - h) / 2f, w, h);
            using (GraphicsPath p = RoundRect(r, h / 2f))
            {
                using (SolidBrush b = new SolidBrush(on ? BadgeBgHover : BadgeBg))
                    g.FillPath(b, p);
                using (Pen pen = new Pen(on ? AccentLine : BadgeBorder, 1f))
                    g.DrawPath(pen, p);
            }

            using (StringFormat sf = new StringFormat())
            {
                sf.LineAlignment = StringAlignment.Center;
                sf.FormatFlags |= StringFormatFlags.NoWrap;
                Rectangle textRect = new Rectangle((int)(r.X + padX), (int)r.Y,
                    tw + 4, (int)h);
                TextRenderer.DrawText(g, text, fBadge, textRect,
                    on ? BadgeFgHover : BadgeFg,
                    TextFormatFlags.Left | TextFormatFlags.VerticalCenter |
                    TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix |
                    TextFormatFlags.NoPadding);
            }

            // Chevron ">".
            float cx = r.Right - padX - chev / 2f;
            float cy = r.Y + h / 2f;
            using (Pen pen = new Pen(on ? BadgeFgHover : BadgeFg, Math.Max(1.5f, Fx(1.6f))))
            {
                pen.StartCap = LineCap.Round;
                pen.EndCap = LineCap.Round;
                pen.LineJoin = LineJoin.Round;
                g.DrawLines(pen, new PointF[] {
                    new PointF(cx - chev / 4f, cy - chev / 3f),
                    new PointF(cx + chev / 4f, cy),
                    new PointF(cx - chev / 4f, cy + chev / 3f)
                });
            }
        }

        private void DrawClose(Graphics g, RectangleF r)
        {
            Color fill = pressClose ? ClosePressed : (hoverClose ? CloseHover : Card);
            using (GraphicsPath p = RoundRect(r, r.Height / 2f))
            {
                using (SolidBrush b = new SolidBrush(fill))
                    g.FillPath(b, p);
                using (Pen pen = new Pen(hoverClose ? CloseBorderHover : CloseBorder, 1f))
                    g.DrawPath(pen, p);
            }
            TextCentered(g, "Close & Exit", fClose, Red, r);
        }

        // ---- glyphs --------------------------------------------------------

        private void DrawIcon(Graphics g, string kind, float x, float y, float d, Color stroke)
        {
            float lw = Math.Max(1.5f, d * 0.045f);
            using (Pen pen = new Pen(stroke, lw))
            {
                pen.StartCap = LineCap.Round;
                pen.EndCap = LineCap.Round;
                pen.LineJoin = LineJoin.Round;

                if (kind == "file")
                {
                    float fx = x + d * 0.32f;
                    float fy = y + d * 0.25f;
                    float fw = d * 0.36f;
                    float fh = d * 0.50f;
                    float fold = d * 0.10f;
                    g.DrawLines(pen, new PointF[] {
                        new PointF(fx, fy),
                        new PointF(fx + fw - fold, fy),
                        new PointF(fx + fw, fy + fold),
                        new PointF(fx + fw, fy + fh),
                        new PointF(fx, fy + fh),
                        new PointF(fx, fy)
                    });
                    g.DrawLine(pen, fx + fw - fold, fy, fx + fw - fold, fy + fold);
                    g.DrawLine(pen, fx + fw - fold, fy + fold, fx + fw, fy + fold);
                    g.DrawLine(pen, fx + fw * 0.22f, fy + fh * 0.55f, fx + fw * 0.78f, fy + fh * 0.55f);
                    g.DrawLine(pen, fx + fw * 0.22f, fy + fh * 0.72f, fx + fw * 0.62f, fy + fh * 0.72f);
                }
                else
                {
                    float mx = x + d * 0.26f;
                    float my = y + d * 0.26f;
                    float mw = d * 0.48f;
                    float mh = d * 0.34f;
                    using (GraphicsPath p = RoundRect(new RectangleF(mx, my, mw, mh), d * 0.05f))
                        g.DrawPath(pen, p);
                    g.DrawLine(pen, x + d / 2f, my + mh, x + d / 2f, y + d * 0.72f);
                    g.DrawLine(pen, x + d * 0.36f, y + d * 0.74f, x + d * 0.64f, y + d * 0.74f);
                }
            }
        }

        // ---- helpers -------------------------------------------------------

        private static GraphicsPath RoundRect(RectangleF r, float radius)
        {
            GraphicsPath p = new GraphicsPath();
            float d = Math.Max(1f, radius * 2f);
            p.AddArc(r.X, r.Y, d, d, 180f, 90f);
            p.AddArc(r.Right - d, r.Y, d, d, 270f, 90f);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0f, 90f);
            p.AddArc(r.X, r.Bottom - d, d, d, 90f, 90f);
            p.CloseFigure();
            return p;
        }

        private static TextFormatFlags NoPad =
            TextFormatFlags.NoPadding | TextFormatFlags.SingleLine |
            TextFormatFlags.NoPrefix;

        private static int TextW(Graphics g, string text, Font f)
        {
            return TextRenderer.MeasureText(g, text, f, new Size(int.MaxValue, int.MaxValue), NoPad).Width;
        }

        private static int TextH(Graphics g, string text, Font f)
        {
            return TextRenderer.MeasureText(g, text, f, new Size(int.MaxValue, int.MaxValue), NoPad).Height;
        }

        private static void TextNoPad(Graphics g, string text, Font f, Color color, float x, float y)
        {
            TextRenderer.DrawText(g, text, f, new Point((int)Math.Round(x), (int)Math.Round(y)), color, NoPad);
        }

        private static void TextCentered(Graphics g, string text, Font f, Color color, RectangleF r)
        {
            Rectangle ri = new Rectangle((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height);
            TextRenderer.DrawText(g, text, f, ri, color,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding);
        }

        // ---- interaction ---------------------------------------------------

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            int card = card1Rect.Contains(e.Location) ? 1 :
                       (card2Rect.Contains(e.Location) ? 2 : 0);
            bool close = closeRect.Contains(e.Location);
            bool toggle = toggleRect.Contains(e.Location);
            if (card != hoverCard || close != hoverClose || toggle != hoverToggle)
            {
                hoverCard = card;
                hoverClose = close;
                hoverToggle = toggle;
                Cursor = (card != 0 || close || toggle) ? Cursors.Hand : Cursors.Default;
                Invalidate();
            }
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            base.OnMouseLeave(e);
            if (hoverCard != 0 || hoverClose || pressClose || hoverToggle)
            {
                hoverCard = 0;
                hoverClose = false;
                pressClose = false;
                hoverToggle = false;
                Cursor = Cursors.Default;
                Invalidate();
            }
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Left && closeRect.Contains(e.Location))
            {
                pressClose = true;
                Invalidate();
            }
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left)
                return;

            bool wasClose = pressClose;
            pressClose = false;

            if (closeRect.Contains(e.Location))
            {
                if (wasClose)
                {
                    Close();
                    return;
                }
            }
            else if (toggleRect.Contains(e.Location))
            {
                ToggleTheme();
            }
            else if (card1Rect.Contains(e.Location))
            {
                OpenInventory();
            }
            else if (card2Rect.Contains(e.Location))
            {
                OpenAddressFile();
            }
            Invalidate();
        }

        // ---- status --------------------------------------------------------

        private void RefreshStatus()
        {
            string address = Program.ResolveAddress();
            if (probing)
                return;
            probing = true;
            if (Program.AutoFinding())
                Discovery.StartAsync();

            Task.Run(delegate
            {
                bool ok = Net.CanReach(address);
                try
                {
                    BeginInvoke((Action)delegate
                    {
                        probing = false;
                        reachable = ok;
                        firstProbeDone = true;
                        Invalidate();
                    });
                }
                catch (InvalidOperationException) { }
            });
        }

        private void OpenInventory()
        {
            string url = "http://" + Program.ResolveAddress() + "/login?theme=" + pal.Name;
            try
            {
                Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "The browser could not be opened.\r\n\r\n" + ex.Message +
                    "\r\n\r\nPlease open this address by hand:\r\n" + url,
                    "CPSC Inventory", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void OpenAddressFile()
        {
            string file = Path.Combine(Program.AppDir(), Program.AddressFileName);
            try
            {
                if (!File.Exists(file))
                {
                    // Created on demand: filling in the last line pins the
                    // address by hand, which then overrides auto-detection.
                    File.WriteAllText(file,
                        "# Optional: type the Admin PC address on the last line" +
                        Environment.NewLine +
                        "# to pin it by hand. The launcher finds the Admin PC" +
                        Environment.NewLine +
                        "# automatically, so this file is normally not needed." +
                        Environment.NewLine +
                        Program.ResolveAddress() + Environment.NewLine);
                }
                Process.Start("notepad.exe", "\"" + file + "\"");
            }
            catch (Exception ex)
            {
                MessageBox.Show(ex.Message, "CPSC Inventory", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                if (statusTimer != null)
                    statusTimer.Dispose();
                if (fEyebrow != null) fEyebrow.Dispose();
                if (fTitle != null) fTitle.Dispose();
                if (fStatus != null) fStatus.Dispose();
                if (fChip != null) fChip.Dispose();
                if (fCardEyebrow != null) fCardEyebrow.Dispose();
                if (fUrl != null) fUrl.Dispose();
                if (fUrlHover != null) fUrlHover.Dispose();
                if (fHelp != null) fHelp.Dispose();
                if (fBadge != null) fBadge.Dispose();
                if (fClose != null) fClose.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
