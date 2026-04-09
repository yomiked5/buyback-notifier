import axios from "axios";

export default defineComponent({
  props: {
    polygonApiKey: {
      type: "string",
      secret: true,
    },
    slackWebhookUrl: {
      type: "string",
      secret: true,
    },
  },
  async run({ steps, $ }) {
    // Replace this with your hosted CSV / Google Sheet export URL if preferred.
    const watchlist = [
      { ticker: "ORCL", sector_etf: "XLK", buyback_watch: true },
      { ticker: "AAPL", sector_etf: "XLK", buyback_watch: true },
      { ticker: "MSFT", sector_etf: "XLK", buyback_watch: true },
      { ticker: "META", sector_etf: "XLC", buyback_watch: true },
      { ticker: "AMZN", sector_etf: "XLY", buyback_watch: false },
    ];

    const marketProxy = "SPY";
    const marketWeaknessThreshold = -0.8;
    const relSectorThreshold = 1.0;
    const relMarketThreshold = 1.25;

    async function prevClose(ticker) {
      const { data } = await axios.get(`https://api.polygon.io/v2/aggs/ticker/${ticker}/prev`, {
        params: { adjusted: true, apiKey: this.polygonApiKey },
      });
      return data.results?.[0]?.c;
    }

    async function lastTrade(ticker) {
      const { data } = await axios.get(`https://api.polygon.io/v2/last/trade/${ticker}`, {
        params: { apiKey: this.polygonApiKey },
      });
      return data.results?.p;
    }

    async function notify(text, fields = []) {
      await axios.post(this.slackWebhookUrl, {
        text,
        blocks: [
          { type: "header", text: { type: "plain_text", text } },
          { type: "section", fields },
        ],
      });
    }

    const marketPrev = await prevClose.call(this, marketProxy);
    const marketLast = await lastTrade.call(this, marketProxy);
    const marketRet = ((marketLast / marketPrev) - 1) * 100;

    if (marketRet > marketWeaknessThreshold) {
      return { skipped: true, reason: "Market not weak enough" };
    }

    const alerts = [];

    for (const row of watchlist) {
      const [stockPrev, stockLast, sectorPrev, sectorLast] = await Promise.all([
        prevClose.call(this, row.ticker),
        lastTrade.call(this, row.ticker),
        prevClose.call(this, row.sector_etf),
        lastTrade.call(this, row.sector_etf),
      ]);

      const stockRet = ((stockLast / stockPrev) - 1) * 100;
      const sectorRet = ((sectorLast / sectorPrev) - 1) * 100;
      const relSector = stockRet - sectorRet;
      const relMarket = stockRet - marketRet;

      if (relSector >= relSectorThreshold && relMarket >= relMarketThreshold) {
        const alert = {
          ticker: row.ticker,
          stockRet: stockRet.toFixed(2),
          sectorRet: sectorRet.toFixed(2),
          marketRet: marketRet.toFixed(2),
          relSector: relSector.toFixed(2),
          relMarket: relMarket.toFixed(2),
          buybackWatch: row.buyback_watch,
        };
        alerts.push(alert);

        await notify(`RESILIENCE: ${row.ticker}`, [
          { type: "mrkdwn", text: `*Stock*\n${alert.stockRet}%` },
          { type: "mrkdwn", text: `*Sector*\n${alert.sectorRet}%` },
          { type: "mrkdwn", text: `*Market*\n${alert.marketRet}%` },
          { type: "mrkdwn", text: `*Rel vs Sector*\n${alert.relSector}%` },
          { type: "mrkdwn", text: `*Rel vs Market*\n${alert.relMarket}%` },
          { type: "mrkdwn", text: `*Buyback Watch*\n${alert.buybackWatch}` },
        ]);
      }
    }

    return { alerts };
  },
});
