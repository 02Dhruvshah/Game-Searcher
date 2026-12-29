using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Windows.Forms;

namespace DiscVaultLauncher
{
    internal sealed class LauncherForm : Form
    {
        private static readonly Color BgCanvas = Color.FromArgb(10, 10, 13);       // #0A0A0D
        private static readonly Color BgSurface = Color.FromArgb(19, 20, 24);      // #131418
        private static readonly Color BgElevated = Color.FromArgb(28, 30, 36);     // #1C1E24
        private static readonly Color BorderSubtle = Color.FromArgb(43, 46, 56);   // #2B2E38
        private static readonly Color PsCobalt = Color.FromArgb(0, 55, 145);       // #003791
        private static readonly Color PsBlue = Color.FromArgb(0, 112, 209);        // #0070D1
        private static readonly Color TextPrimary = Color.White;                   // #FFFFFF
        private static readonly Color TextSecondary = Color.FromArgb(161, 166, 179); // #A1A6B3

        private readonly string _repoRoot;
        private readonly Label _statusLabel;

        public LauncherForm(string repoRoot)
        {
            _repoRoot = repoRoot;
            Text = "DiscVault Launcher";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(470, 352);
            BackColor = BgCanvas;
            ForeColor = TextPrimary;
            Font = new Font("Segoe UI", 9.5f, FontStyle.Regular, GraphicsUnit.Point);

            try
            {
                Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            }
            catch
            {
                // Keep default window icon if extraction fails
            }

            var headerPanel = new Panel
            {
                Location = new Point(16, 16),
                Size = new Size(438, 78),
                BackColor = BgSurface
            };
            headerPanel.Paint += HeaderPanel_Paint;

            var titleLabel = new Label
            {
                Text = "DiscVault",
                Location = new Point(74, 14),
                AutoSize = true,
                Font = new Font("Segoe UI", 16f, FontStyle.Bold, GraphicsUnit.Point),
                ForeColor = TextPrimary,
                BackColor = Color.Transparent
            };

            var subLabel = new Label
            {
                Text = "PS4 & PS5 Physical Tracker · Local Control",
                Location = new Point(76, 44),
                AutoSize = true,
                Font = new Font("Segoe UI", 9f, FontStyle.Regular, GraphicsUnit.Point),
                ForeColor = TextSecondary,
                BackColor = Color.Transparent
            };

            headerPanel.Controls.Add(titleLabel);
            headerPanel.Controls.Add(subLabel);
            Controls.Add(headerPanel);

            var btnLaunchLocal = MakeButton(
                "Launch Local Dashboard",
                "Starts FastAPI via run.bat and opens localhost dashboard",
                new Point(16, 108),
                isPrimary: true
            );
            btnLaunchLocal.Click += (_, __) => LaunchLocalDashboard();

            var btnHomeRefresh = MakeButton(
                "Home-IP Refresh (IN Blocked Stores)",
                "Scrapes gameloot, gamenation, amazon_in, flipkart & prompts before push",
                new Point(16, 174),
                isPrimary: false
            );
            btnHomeRefresh.Click += (_, __) => LaunchHomeIpRefresh();

            var btnLiveSite = MakeButton(
                "Open Live Website",
                "https://02dhruvshah.github.io/Game-Searcher/",
                new Point(16, 240),
                isPrimary: false
            );
            btnLiveSite.Click += (_, __) => OpenLiveWebsite();

            Controls.Add(btnLaunchLocal);
            Controls.Add(btnHomeRefresh);
            Controls.Add(btnLiveSite);

            _statusLabel = new Label
            {
                Text = "Ready · Select an explicit action (no auto-scrape on startup)",
                Location = new Point(16, 314),
                Size = new Size(438, 22),
                Font = new Font("Segoe UI", 8.5f, FontStyle.Regular, GraphicsUnit.Point),
                ForeColor = TextSecondary
            };
            Controls.Add(_statusLabel);
        }

        private static void HeaderPanel_Paint(object sender, PaintEventArgs e)
        {
            var pnl = (Panel)sender;
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;

            using (var pen = new Pen(BorderSubtle, 1f))
            {
                g.DrawRectangle(pen, 0, 0, pnl.Width - 1, pnl.Height - 1);
            }

            // Minimal PlayStation optical disc emblem
            var rect = new Rectangle(16, 15, 46, 46);
            using (var brush = new LinearGradientBrush(rect, PsBlue, PsCobalt, 45f))
            {
                g.FillEllipse(brush, rect);
            }
            using (var ringPen = new Pen(Color.FromArgb(140, 210, 255), 1.4f))
            {
                g.DrawEllipse(ringPen, rect);
            }
            using (var hubBrush = new SolidBrush(Color.FromArgb(40, 75, 130)))
            {
                g.FillEllipse(hubBrush, 30, 29, 18, 18);
            }
            using (var holeBrush = new SolidBrush(BgCanvas))
            {
                g.FillEllipse(holeBrush, 34, 33, 10, 10);
            }
        }

        private static Button MakeButton(string title, string subtitle, Point loc, bool isPrimary)
        {
            var btn = new Button
            {
                Location = loc,
                Size = new Size(438, 54),
                FlatStyle = FlatStyle.Flat,
                BackColor = isPrimary ? PsBlue : BgElevated,
                ForeColor = TextPrimary,
                TextAlign = ContentAlignment.MiddleLeft,
                Padding = new Padding(14, 0, 14, 0),
                Cursor = Cursors.Hand,
                Text = title + Environment.NewLine + subtitle
            };
            btn.FlatAppearance.BorderSize = 1;
            btn.FlatAppearance.BorderColor = isPrimary ? PsBlue : BorderSubtle;
            btn.FlatAppearance.MouseOverBackColor = isPrimary ? Color.FromArgb(0, 126, 230) : Color.FromArgb(36, 39, 48);
            btn.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold, GraphicsUnit.Point);
            return btn;
        }

        private void LaunchLocalDashboard()
        {
            var runBat = Path.Combine(_repoRoot, "run.bat");
            if (!File.Exists(runBat))
            {
                MessageBox.Show("Could not find run.bat in:\n" + _repoRoot, "DiscVault", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = runBat,
                    WorkingDirectory = _repoRoot,
                    UseShellExecute = true
                });
                _statusLabel.Text = "Started local dashboard (run.bat)";
            }
            catch (Exception ex)
            {
                MessageBox.Show("Failed to launch run.bat:\n" + ex.Message, "DiscVault", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void LaunchHomeIpRefresh()
        {
            var pyExe = Path.Combine(_repoRoot, ".venv", "Scripts", "python.exe");
            var script = Path.Combine(_repoRoot, "backend", "export_snapshot.py");
            if (!File.Exists(pyExe) || !File.Exists(script))
            {
                MessageBox.Show(
                    "Python venv or export_snapshot.py was not found.\nLaunch run.bat once first to initialize .venv.",
                    "DiscVault",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning
                );
                return;
            }

            var psCmd =
                "& '.\\.venv\\Scripts\\python.exe' 'backend\\export_snapshot.py' --only-stores gameloot,gamenation,amazon_in,flipkart; " +
                "if ($LASTEXITCODE -eq 0) { " +
                "  Write-Host ''; Write-Host '--- Snapshot Updated ---' -ForegroundColor Cyan; " +
                "  git status -s public/prices.json public/history.json; " +
                "  $ans = Read-Host 'Commit and push public/prices.json & public/history.json? (y/N)'; " +
                "  if ($ans -match '^(y|yes)$') { " +
                "    git add public/prices.json public/history.json; " +
                "    git commit -m 'chore: home-ip IN store refresh'; " +
                "    git push; " +
                "  } else { Write-Host 'Skipped git push.' } " +
                "} else { Write-Host '[ERROR] Refresh failed.' -ForegroundColor Red }";

            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = "powershell.exe",
                    Arguments = "-NoExit -ExecutionPolicy Bypass -Command \"" + psCmd + "\"",
                    WorkingDirectory = _repoRoot,
                    UseShellExecute = true
                });
                _statusLabel.Text = "Opened Home-IP Refresh console (manual y/N before push)";
            }
            catch (Exception ex)
            {
                MessageBox.Show("Failed to open PowerShell:\n" + ex.Message, "DiscVault", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void OpenLiveWebsite()
        {
            const string url = "https://02dhruvshah.github.io/Game-Searcher/";
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = url,
                    UseShellExecute = true
                });
                _statusLabel.Text = "Opened " + url;
            }
            catch (Exception ex)
            {
                MessageBox.Show("Could not open browser:\n" + ex.Message, "DiscVault", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }
    }

    internal static class Program
    {
        private static string ResolveRepoRoot()
        {
            var dir = AppDomain.CurrentDomain.BaseDirectory;
            for (int i = 0; i < 4 && !string.IsNullOrEmpty(dir); i++)
            {
                if (File.Exists(Path.Combine(dir, "run.bat")) &&
                    File.Exists(Path.Combine(dir, "backend", "export_snapshot.py")))
                {
                    return dir;
                }
                var parent = Directory.GetParent(dir);
                dir = parent != null ? parent.FullName : string.Empty;
            }
            return AppDomain.CurrentDomain.BaseDirectory;
        }

        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new LauncherForm(ResolveRepoRoot()));
        }
    }
}
