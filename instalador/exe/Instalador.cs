// Instalador do ChatRT: baixa o instalador da release e o executa no PowerShell.
// Compilado por instalador/empacotar.ps1 (csc.exe do .NET Framework, que já vem no Windows).
// Com /define:ATUALIZADOR vira o Atualizar-ChatRT.exe: o mesmo instalador com -Atualizar, que troca
// só o código e o site (cerca de 10 MB) e mantém banco, modelo, conversas e credencial.
using System;
using System.Diagnostics;
using System.Reflection;
using System.Text;

#if ATUALIZADOR
[assembly: AssemblyTitle("Atualizador do ChatRT")]
[assembly: AssemblyDescription("Atualiza o ChatRT para a versão mais nova, mantendo os dados")]
#else
[assembly: AssemblyTitle("Instalador do ChatRT")]
[assembly: AssemblyDescription("Instala o ChatRT, assistente da reforma tributária, sem Docker")]
#endif
[assembly: AssemblyProduct("ChatRT")]
[assembly: AssemblyCompany("Rafael Santos")]
[assembly: AssemblyCopyright("Copyright © Rafael Santos")]
[assembly: AssemblyVersion("0.3.1.0")]
[assembly: AssemblyFileVersion("0.3.1.0")]

static class Instalador
{
    const string Url = "https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download/instalar.ps1";

    static int Main(string[] args)
    {
#if ATUALIZADOR
        Console.Title = "Atualizar ChatRT";
        Console.WriteLine("ChatRT - atualizador (Rafael Santos)");
        Console.WriteLine("Baixa cerca de 10 MB. Banco, conversas e credencial continuam como estao.");
        Console.WriteLine();
        var rep = new StringBuilder(" -Atualizar");
#else
        Console.Title = "Instalar ChatRT";
        Console.WriteLine("ChatRT - instalador (Rafael Santos)");
        Console.WriteLine("Baixa cerca de 1 GB e leva alguns minutos. Nao precisa de administrador.");
        Console.WriteLine();
        var rep = new StringBuilder();
#endif

        // repassa os parametros (-Raiz, -Credencial ...) ao instalar.ps1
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
#if ATUALIZADOR
        Console.WriteLine(rc == 0 ? "Atualizado. Abra o ChatRT pelo atalho. Pressione uma tecla para fechar." : "A atualizacao terminou com erro (codigo " + rc + "). Pressione uma tecla para fechar.");
#else
        Console.WriteLine(rc == 0 ? "Pronto. Pressione uma tecla para fechar." : "O instalador terminou com erro (codigo " + rc + "). Pressione uma tecla para fechar.");
#endif
        if (!Console.IsInputRedirected) Console.ReadKey(true);
        return rc;
    }
}
