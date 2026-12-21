// Instalador do ChatRT: baixa o instalador da release e o executa no PowerShell.
// Compilado por instalador/empacotar.ps1 (csc.exe do .NET Framework, que já vem no Windows).
using System;
using System.Diagnostics;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("Instalador do ChatRT")]
[assembly: AssemblyProduct("ChatRT")]
[assembly: AssemblyCompany("Rafael Santos")]
[assembly: AssemblyCopyright("Copyright © Rafael Santos")]
[assembly: AssemblyDescription("Instala o ChatRT, assistente da reforma tributária, sem Docker")]
[assembly: AssemblyVersion("0.2.1.0")]
[assembly: AssemblyFileVersion("0.2.1.0")]

static class Instalador
{
    const string Url = "https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download/instalar.ps1";

    static int Main(string[] args)
    {
        Console.Title = "Instalar ChatRT";
        Console.WriteLine("ChatRT - instalador (Rafael Santos)");
        Console.WriteLine("Baixa cerca de 1 GB e leva alguns minutos. Nao precisa de administrador.");
        Console.WriteLine();

        // repassa os parametros (-Raiz, -Credencial ...) ao instalar.ps1
        var rep = new StringBuilder();
        foreach (var a in args)
            rep.Append(a.StartsWith("-") ? " " + a : " '" + a.Replace("'", "''") + "'");

        string cmd = "$ProgressPreference='SilentlyContinue'; "
                   + "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; "
                   + "$b = irm '" + Url + "'; "
                   + "& ([scriptblock]::Create($b))" + rep + "; exit $LASTEXITCODE";

        var psi = new ProcessStartInfo("powershell.exe",
            "-NoProfile -ExecutionPolicy Bypass -Command \"" + cmd.Replace("\"", "\\\"") + "\"");
        psi.UseShellExecute = false;
        int rc;
        try
        {
            using (var p = Process.Start(psi)) { p.WaitForExit(); rc = p.ExitCode; }
        }
        catch (Exception e)
        {
            Console.WriteLine("Nao consegui abrir o PowerShell: " + e.Message);
            rc = 1;
        }

        Console.WriteLine();
        Console.WriteLine(rc == 0 ? "Pronto. Pressione uma tecla para fechar." : "O instalador terminou com erro (codigo " + rc + "). Pressione uma tecla para fechar.");
        if (!Console.IsInputRedirected) Console.ReadKey(true);
        return rc;
    }
}
