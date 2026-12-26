# Demo do Zelador

Alvo da demo ao vivo: uma calculadora com testes, testada pelo workflow
"Demo calculadora" (`.github/workflows/demo.yml`).

Para quebrar o CI de propósito:

```bash
git checkout -b demo/quebra
sed -i 's/return a + b/return a - b/' demo/calc.py
git commit -am "demo: quebra a soma" && git push -u origin demo/quebra
```

O workflow falha, o GitHub avisa o Sprite, e o Zelador abre um draft PR
contra `demo/quebra` com o conserto e a explicação em português.
