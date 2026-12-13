# Política de segurança

## Como relatar uma vulnerabilidade

Não abra issue pública para falhas de segurança. Use o relato privado do GitHub:
aba **Security** do repositório → **Report a vulnerability**
([Private vulnerability reporting](https://docs.github.com/pt/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)).

Inclua, se possível:

- o que foi encontrado e onde (arquivo, comando, versão ou commit);
- como reproduzir;
- o impacto esperado.

O relato é confirmado em até 7 dias, e a correção é combinada com quem relatou antes de qualquer divulgação.

## Versões cobertas

O projeto está em desenvolvimento inicial (0.x). Só a branch `main` recebe correções.

## Segredos

Credenciais do INLABS e chaves de API ficam apenas no `.env` local, que nunca entra no Git
(veja `.env.example`). Se você achar um segredo exposto no histórico, relate pelo canal acima.
