import { api } from "../api.js";

export const RiskPanel = {
  name: "RiskPanel",
  data() {
    return { alerts: [], shadow: [], scanning: false, showShadow: false };
  },
  async mounted() {
    await this.load();
  },
  template: `
  <section>
    <h2>风控尺</h2>
    <div class="sim-bar">
      <button :disabled="scanning" @click="scan">扫描组合风险</button>
      <button @click="toggleShadow">{{ showShadow ? '返回首警列表' : '重入影档（归档互证）' }}</button>
    </div>
    <table v-show="!showShadow" class="data-table" style="margin-top:0.75rem">
      <thead><tr><th>级别</th><th>类别</th><th>摘要</th><th>重入</th><th>时间</th><th></th></tr></thead>
      <tbody>
        <tr v-for="a in alerts" :key="a.id">
          <td :class="{ 'alert-warn': a.级别==='拦截' }">{{ a.级别 }}</td>
          <td>{{ a.类别 }}</td>
          <td>{{ a.摘要 }}</td>
          <td>
            <span v-if="a.重入次数 > 0" class="alert-warn">重入 {{ a.重入次数 }} 次</span>
            <span v-else>首警</span>
          </td>
          <td>{{ a.产生时间 }}</td>
          <td><button @click="dismiss(a.id)">处置</button></td>
        </tr>
      </tbody>
    </table>
    <table v-show="showShadow" class="data-table" style="margin-top:0.75rem">
      <thead><tr><th>告警键</th><th>类别</th><th>摘要</th><th>序号</th><th>是否重入</th><th>归档时间</th></tr></thead>
      <tbody>
        <tr v-for="r in shadow" :key="r.id">
          <td class="num">{{ r.告警键 }}</td>
          <td>{{ r.类别 }}</td>
          <td>{{ r.摘要 }}</td>
          <td class="num">{{ r.重入序号 }}</td>
          <td :class="{ 'alert-warn': r.是否重入 === 1 }">{{ r.是否重入 === 1 ? '重入' : '首入' }}</td>
          <td>{{ r.归档时间 }}</td>
        </tr>
      </tbody>
    </table>
    <p v-show="showShadow" class="num" style="font-size:0.8rem;opacity:0.75">
      影档只作归档留痕，不计入未处置告警红点与处置队列。
    </p>
  </section>
  `,
  methods: {
    async load() {
      const data = await api.alerts();
      this.alerts = data.items || [];
    },
    async loadShadow() {
      const data = await api.reentryAlerts();
      this.shadow = data.items || [];
    },
    async toggleShadow() {
      this.showShadow = !this.showShadow;
      if (this.showShadow) {
        await this.loadShadow();
      }
    },
    async dismiss(id) {
      await api.dismissAlert(id);
      await this.load();
    },
    async scan() {
      this.scanning = true;
      try {
        await api.riskScan();
        await this.load();
        if (this.showShadow) {
          await this.loadShadow();
        }
      } finally {
        this.scanning = false;
      }
    },
  },
};
