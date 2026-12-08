# 台灣地方政府組織圖 — Level 1（22 縣市總覽）

- **真值來源**：`data/org_tree/local_gov_level1.json`
- **統計**：直轄市 6、市 3、縣 13，共計 **22 個地方政府**。

```mermaid
flowchart TD
    ROOT["中華民國地方自治團體 (Level 0)"]
    ROOT --> M["直轄市 (6)"]
    ROOT --> C["市 (3)"]
    ROOT --> CO["縣 (13)"]

    M --> TPE["臺北市政府"]
    M --> NWT["新北市政府"]
    M --> TAO["桃園市政府"]
    M --> TXG["臺中市政府"]
    M --> TNN["臺南市政府"]
    M --> KHH["高雄市政府"]

    C --> KEE["基隆市政府"]
    C --> HSZ["新竹市政府"]
    C --> CYI["嘉義市政府"]

    CO --> HSQ["新竹縣政府"]
    CO --> MIA["苗栗縣政府"]
    CO --> CHA["彰化縣政府"]
    CO --> NAN["南投縣政府"]
    CO --> YUN["雲林縣政府"]
    CO --> CYQ["嘉義縣政府"]
    CO --> PIF["屏東縣政府"]
    CO --> ILA["宜蘭縣政府"]
    CO --> HUA["花蓮縣政府"]
    CO --> TTT["臺東縣政府"]
    CO --> PEN["澎湖縣政府"]
    CO --> KIN["金門縣政府"]
    CO --> LIE["連江縣政府"]
```
