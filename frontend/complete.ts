import type {FullResult, Reporter, Suite, FullConfig} from "@playwright/test/reporter";

export default class Complete implements Reporter {
  private suite?: Suite;
  onBegin(_config:FullConfig,suite:Suite){this.suite=suite}
  async onEnd(result:FullResult){
    const tests=this.suite?.allTests() ?? [];
    if(result.status==="passed" && (!tests.length || tests.some(t=>t.results.at(-1)?.status!=="passed"))){
      console.error("All selected cases must run and pass.");
      return {status:"failed" as const};
    }
  }
}
