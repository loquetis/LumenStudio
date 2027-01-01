using System.IO;
using FlaUI.Core;
using FlaUI.Core.AutomationElements;
using FlaUI.Core.Definitions;
using FlaUI.Core.Input;
using FlaUI.Core.Tools;
using FlaUI.UIA3;

namespace LumenStudio.UiTests;

public class SmokeTests
{
    [Fact]
    public void Mock_app_navigates_queues_a_job_and_opens_viewer()
    {
        var exe = Environment.GetEnvironmentVariable("LUMEN_APP_EXE");
        Assert.False(string.IsNullOrWhiteSpace(exe), "LUMEN_APP_EXE must point at LumenStudio.exe");
        var data = Path.Combine(Path.GetTempPath(), "lumen-ui-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(data);
        using var automation = new UIA3Automation();
        using var app = Application.Launch(new System.Diagnostics.ProcessStartInfo
        {
            FileName = exe,
            Arguments = $"--mock --data-dir \"{data}\"",
            UseShellExecute = false,
        });
        try
        {
            var window = Retry.WhileNull(() => app.GetMainWindow(automation), TimeSpan.FromSeconds(40)).Result;
            Assert.NotNull(window);
            var engineReady = Retry.WhileNull(() =>
            {
                var status = window!.FindFirstDescendant(cf => cf.ByAutomationId("EngineStatus"));
                return status != null && (status.Name ?? "").Contains("ready") ? status : null;
            }, TimeSpan.FromSeconds(40), ignoreException: true).Result;
            Assert.NotNull(engineReady);

            foreach (var id in new[] { "NavHome", "NavImage", "NavVideo", "NavAutoVideo", "NavMusic", "NavProjects", "NavLibrary", "NavModels", "NavQueue", "NavSettings" })
            {
                var button = window!.FindFirstDescendant(cf => cf.ByAutomationId(id))?.AsButton();
                Assert.NotNull(button);
                button!.Invoke();
                Wait.UntilInputIsProcessed();
            }

            window!.FindFirstDescendant(cf => cf.ByAutomationId("NavImage"))!.AsButton().Invoke();
            var generate = Retry.WhileNull(() => window.FindFirstDescendant(cf => cf.ByAutomationId("GenerateImage"))?.AsButton(), TimeSpan.FromSeconds(10)).Result;
            Assert.NotNull(generate);
            generate!.Invoke();

            var cardReady = Retry.WhileFalse(() =>
            {
                window.FindFirstDescendant(cf => cf.ByAutomationId("NavLibrary"))!.AsButton().Invoke();
                Wait.UntilInputIsProcessed();
                return window.FindFirstDescendant(cf => cf.ByAutomationId("AssetCard")) != null;
            }, TimeSpan.FromSeconds(90), ignoreException: true).Result;
            if (!cardReady)
            {
                var text = string.Join(" | ", window.FindAllDescendants().Select(e => e.Name).Where(n => !string.IsNullOrWhiteSpace(n)).Take(40));
                Assert.Fail("Library card did not appear. UI: " + text);
            }

            var card = window.FindFirstDescendant(cf => cf.ByAutomationId("AssetCard"));
            Assert.NotNull(card);
            card!.DoubleClick();
            var viewer = Retry.WhileNull(() =>
            {
                var owned = window.ModalWindows.FirstOrDefault(w => w.AutomationId == "ViewerWindow" || (w.Title ?? "").StartsWith("Viewer"));
                if (owned != null) return owned;
                return automation.GetDesktop().FindFirstChild(cf => cf.ByAutomationId("ViewerWindow"));
            }, TimeSpan.FromSeconds(20)).Result;
            if (viewer == null)
            {
                var titles = string.Join(" | ", automation.GetDesktop().FindAllChildren().Select(w => w.Name));
                Assert.Fail("Viewer window did not open. Desktop windows: " + titles);
            }
            viewer!.FindFirstDescendant(cf => cf.ByAutomationId("ViewerOpen"));
            viewer.AsWindow().Close();
            var toast = Retry.WhileNull(() =>
            {
                var status = window.FindFirstDescendant(cf => cf.ByAutomationId("ToastStatus"));
                return status != null && (status.Name ?? "").Contains("Notified") ? status : null;
            }, TimeSpan.FromSeconds(20), ignoreException: true).Result;
            Assert.NotNull(toast);
        }
        finally
        {
            app.Close();
            try { app.Kill(); } catch { /* already closed */ }
        }
    }

    private static string WindowText(AutomationElement window)
    {
        return string.Join(" ", window.FindAllDescendants(cf => cf.ByControlType(ControlType.Text)).Select(e => e.Name));
    }
}
