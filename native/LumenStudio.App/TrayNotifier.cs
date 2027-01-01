using System.Drawing;
using System.Windows.Forms;

namespace LumenStudio.App;

public sealed class TrayNotifier : IDisposable
{
    private readonly NotifyIcon _icon;

    public TrayNotifier()
    {
        _icon = new NotifyIcon
        {
            Visible = true,
            Text = "Lumen Studio",
            Icon = LoadIcon(),
        };
    }

    private static System.Drawing.Icon LoadIcon()
    {
        try
        {
            var path = Environment.ProcessPath;
            if (!string.IsNullOrWhiteSpace(path))
                return System.Drawing.Icon.ExtractAssociatedIcon(path) ?? SystemIcons.Application;
        }
        catch { /* Fall back to the stock application icon. */ }
        return SystemIcons.Application;
    }

    public void Show(string title, string body)
    {
        _icon.BalloonTipTitle = title;
        _icon.BalloonTipText = body;
        _icon.ShowBalloonTip(4000);
    }

    public void Dispose()
    {
        _icon.Visible = false;
        _icon.Dispose();
    }
}
