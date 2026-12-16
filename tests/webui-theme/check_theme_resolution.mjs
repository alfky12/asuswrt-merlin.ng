#!/usr/bin/env node
/*
 * Behavioural matrix for the state.js theme block.
 *
 * Extracts the marker-delimited block from state.js and runs it in a fresh
 * node:vm context with mocked document/parent/isSupport.
 * No dependencies.
 */

import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(here, '../..');
const statePath = resolve(repoRoot, 'release/src/router/www/state.js');
const loginPath = resolve(repoRoot, 'release/src/router/www/Main_Login.asp');

const START = '/* WEBUI_THEME_START */';
const END = '/* WEBUI_THEME_END */';
const LOGIN_START = '/* WEBUI_THEME_LOGIN_START';
const LOGIN_END = '/* WEBUI_THEME_LOGIN_END */';
const LOGIN_CSS = '/css/webui-modern/webui-modern-login.css';
const LOGIN_LIGHT_CSS = '/css/webui-modern/webui-modern-login-light.css';
const LOGIN_WRT6_CSS = '/css/webui-modern/webui-modern-login-wrt6.css';
const LOGIN_WRT6_DARK_CSS = '/css/webui-modern/webui-modern-login-wrt6-dark.css';
const MODERN = 'modern';
const MODERN_LIGHT = 'modern-light';
const WRT6 = 'wrt6';
const WRT6_DARK = 'wrt6-dark';
const MODERN_HREFS = [
  '/css/color-table.css',
  '/css/webui-modern/webui-modern.css',
  '/css/webui-modern/webui-modern-icons.css',
  '/css/webui-modern/webui-modern-pages.css',
];
const MODERN_LIGHT_HREFS = [
  ...MODERN_HREFS,
  '/css/webui-modern/webui-modern-light.css',
];
const MODERN_WRT6_HREFS = [
  ...MODERN_LIGHT_HREFS,
  '/css/webui-modern/webui-modern-wrt6.css',
];
const MODERN_WRT6_DARK_HREFS = [
  ...MODERN_HREFS,
  '/css/webui-modern/webui-modern-wrt6.css',
  '/css/webui-modern/webui-modern-wrt6-dark.css',
];
const GATES = ['rog', 'tuf', 'TS_UI', 'UI4', 'business', 'proart', 'webWrapper', 'webWrapperThrow', 'gundam', 'kimetsu', 'eva'];
const LOGIN_SUPPORT_GATES = ['rog', 'tuf', 'TS_UI', 'UI4', 'business', 'proart'];

function fail(message) {
  console.log(`FAIL matrix: ${message}`);
}

function arraysEqual(left, right) {
  return left.length === right.length && left.every((value, index) => value === right[index]);
}

function createDocument(readyState) {
  const written = [];
  const appended = [];
  const attributes = [];
  const head = {
    appendChild(element) {
      appended.push(element);
      return element;
    },
  };
  const document = {
    readyState,
    head,
    documentElement: {
      setAttribute(name, value) {
        attributes.push([name, value]);
      },
    },
    write(...chunks) {
      written.push(chunks.join(''));
    },
    writeln(...chunks) {
      written.push(`${chunks.join('')}\n`);
    },
    createElement(tag) {
      return {
        tagName: String(tag).toUpperCase(),
        setAttribute(name, value) {
          this[name] = value;
        },
      };
    },
    getElementsByTagName(name) {
      return String(name).toLowerCase() === 'head' ? [head] : [];
    },
  };
  return { document, written, appended, attributes };
}

function makeCase(gate, requested, readyState) {
  const config = {
    gate,
    requested,
    readyState,
    supported: gate === null,
    flags: [],
    webWrapper: false,
    gundam: false,
    kimetsu: false,
    eva: false,
  };
  if (gate === 'webWrapper') {
    config.webWrapper = true;
  } else if (gate === 'webWrapperThrow') {
    config.webWrapper = 'throw';
  } else if (gate === 'gundam' || gate === 'kimetsu' || gate === 'eva') {
    config[gate] = true;
  } else if (gate !== null) {
    config.flags.push(gate);
  }
  return config;
}

function runBlock(block, config) {
  const { document, written, appended, attributes } = createDocument(config.readyState);
  const sandbox = {
    _webuiThemeRequestedModern: config.requested === MODERN,
    _webuiThemeRequestedLight: config.requested === MODERN_LIGHT,
    _webuiThemeRequestedWrt6: config.requested === WRT6,
    _webuiThemeRequestedWrt6Dark: config.requested === WRT6_DARK,
    isSupport(name) {
      return config.flags.includes(name) ? 1 : 0;
    },
    isGundam: config.gundam,
    isKimetsu: config.kimetsu,
    isEva: config.eva,
    parent: config.webWrapper === 'throw'
      ? makeLoginParent('throw')
      : config.webWrapper ? { webWrapper: {} } : {},
    document,
    console,
    CoBrand: '',
    based_modelid: 'RT-AX82U',
    support_site_modelid: 'RT-AX82U',
    productid: 'RT-AX82U',
    location: {
      pathname: '/index.asp',
      search: '',
      href: 'http://router.asus.com/index.asp',
    },
  };
  sandbox.window = sandbox;
  const context = vm.createContext(sandbox);
  vm.runInContext(block, context, { filename: 'state.js (WEBUI_THEME block)' });
  return {
    theme: sandbox.window.webuiTheme,
    written,
    appended,
    attributes,
  };
}

function hrefsFromWrites(written) {
  const hrefs = [];
  for (const chunk of written) {
    for (const match of chunk.matchAll(/\bhref\s*=\s*["']([^"']+)["']/gi)) {
      hrefs.push(match[1]);
    }
  }
  return hrefs;
}

function hrefsFromAppends(appended) {
  return appended.map((element) => element.href).filter((href) => typeof href === 'string');
}

function makeLoginParent(webWrapper) {
  if (webWrapper === 'throw') {
    return Object.defineProperty({}, 'webWrapper', {
      get() {
        throw new Error('cross-origin parent');
      },
    });
  }
  return webWrapper ? { webWrapper: true } : {};
}

function replaceLoginAspTags(block, config) {
  const replace = (source, tag, value) => {
    if (!source.includes(tag)) {
      throw new Error(`missing ASP tag ${tag}`);
    }
    return source.split(tag).join(value);
  };

  let rendered = block;
  rendered = replace(
    rendered,
    '<% nvram_match("webui_theme_mode","modern","1"); %>',
    config.requested === MODERN ? '"1"' : '""',
  );
  rendered = replace(
    rendered,
    '<% nvram_match("webui_theme_mode","modern-light","1"); %>',
    config.requested === MODERN_LIGHT ? '"1"' : '""',
  );
  rendered = replace(
    rendered,
    '<% nvram_match("webui_theme_mode","wrt6","1"); %>',
    config.requested === WRT6 ? '"1"' : '""',
  );
  rendered = replace(
    rendered,
    '<% nvram_match("webui_theme_mode","wrt6-dark","1"); %>',
    config.requested === WRT6_DARK ? '"1"' : '""',
  );
  for (const value of ['1', '2', '3']) {
    rendered = replace(
      rendered,
      `<% nvram_match("CoBrand","${value}","1"); %>`,
      config.coBrand === value ? '"1"' : '""',
    );
  }
  rendered = replace(
    rendered,
    '<% nvram_get("territory_code"); %>',
    config.territory,
  );
  return rendered;
}

function runLoginBlock(block, config) {
  const attributes = [];
  const written = [];
  const sandbox = {
    isSupport(name) {
      return config.flags.includes(name) ? 1 : 0;
    },
    parent: makeLoginParent(config.webWrapper),
    document: {
      documentElement: {
        setAttribute(name, value) {
          attributes.push([name, String(value)]);
        },
      },
      write(...chunks) {
        written.push(chunks.join(''));
      },
    },
  };
  const context = vm.createContext(sandbox);
  vm.runInContext(block, context, {
    filename: 'Main_Login.asp (WEBUI_THEME_LOGIN block)',
  });
  return {
    themeAttributes: attributes
      .filter(([name]) => name === 'data-webui-theme')
      .map(([, value]) => value),
    variantAttributes: attributes
      .filter(([name]) => name === 'data-webui-variant')
      .map(([, value]) => value),
    skinAttributes: attributes
      .filter(([name]) => name === 'data-webui-skin')
      .map(([, value]) => value),
    hrefs: hrefsFromWrites(written),
  };
}

function checkLoginCase(block, config) {
  let result;
  try {
    result = runLoginBlock(replaceLoginAspTags(block, config), config);
  } catch (error) {
    const message = error && error.stack ? error.stack.split('\n')[0] : String(error);
    return [`${config.name}: gate threw ${message}`];
  }

  const problems = [];
  if (result.themeAttributes.length !== 1) {
    problems.push(
      `${config.name}: data-webui-theme was set ${result.themeAttributes.length} ` +
        `times, expected once`,
    );
  } else if (result.themeAttributes[0] !== config.expected) {
    problems.push(
      `${config.name}: data-webui-theme=${JSON.stringify(result.themeAttributes[0])}, ` +
        `expected ${JSON.stringify(config.expected)}`,
    );
  }

  if (config.expected === 'modern') {
    const expectedResolved = resolvedMode(config.requested);
    const expectedVariant = expectedResolved === WRT6_DARK ? 'dark' : 'light';
    const expectedSkin = expectedResolved ? 'wrt6' : null;
    if (result.variantAttributes.length !== 1) {
      problems.push(
        `${config.name}: data-webui-variant was set ` +
          `${result.variantAttributes.length} times, expected once`,
      );
    } else if (result.variantAttributes[0] !== expectedVariant) {
      problems.push(
        `${config.name}: data-webui-variant=` +
          `${JSON.stringify(result.variantAttributes[0])}, ` +
          `expected ${JSON.stringify(expectedVariant)}`,
      );
    }
    if (expectedSkin) {
      if (result.skinAttributes.length !== 1) {
        problems.push(
          `${config.name}: data-webui-skin was set ` +
            `${result.skinAttributes.length} times, expected once`,
        );
      } else if (result.skinAttributes[0] !== expectedSkin) {
        problems.push(
          `${config.name}: data-webui-skin=` +
            `${JSON.stringify(result.skinAttributes[0])}, ` +
            `expected ${JSON.stringify(expectedSkin)}`,
        );
      }
    } else if (result.skinAttributes.length > 0) {
      problems.push(
        `${config.name}: non-wrt6 mode set data-webui-skin=` +
          `${JSON.stringify(result.skinAttributes)}`,
      );
    }
    let expectedHrefs = [LOGIN_CSS];
    if (expectedResolved === WRT6) {
      expectedHrefs = [LOGIN_CSS, LOGIN_LIGHT_CSS, LOGIN_WRT6_CSS];
    } else if (expectedResolved === WRT6_DARK) {
      expectedHrefs = [LOGIN_CSS, LOGIN_WRT6_DARK_CSS];
    }
    if (!arraysEqual(result.hrefs, expectedHrefs)) {
      problems.push(
        `${config.name}: document.write hrefs ${JSON.stringify(result.hrefs)} ` +
          `!= ${JSON.stringify(expectedHrefs)}`,
      );
    }
  } else {
    if (result.variantAttributes.length > 0) {
      problems.push(
        `${config.name}: legacy mode set data-webui-variant=` +
          `${JSON.stringify(result.variantAttributes)}`,
      );
    }
    if (result.skinAttributes.length > 0) {
      problems.push(
        `${config.name}: legacy mode set data-webui-skin=` +
          `${JSON.stringify(result.skinAttributes)}`,
      );
    }
    if (result.hrefs.length > 0) {
      problems.push(
        `${config.name}: legacy mode injected links ${JSON.stringify(result.hrefs)}`,
      );
    }
  }
  return problems;
}

function loginCases() {
  const base = {
    requested: MODERN,
    flags: [],
    coBrand: '',
    territory: 'US/01',
    webWrapper: false,
    expected: 'modern',
  };
  const cases = [
    {
      ...base,
      name: 'modern: all support keys false, no CoBrand, non-GD territory',
    },
    {
      ...base,
      name: 'modern-light: all support keys false, no CoBrand, non-GD territory',
      requested: MODERN_LIGHT,
    },
    {
      ...base,
      name: 'wrt6: all support keys false, no CoBrand, non-GD territory',
      requested: WRT6,
    },
    {
      ...base,
      name: 'wrt6-dark: all support keys false, no CoBrand, non-GD territory',
      requested: WRT6_DARK,
    },
    { ...base, name: 'legacy requested', requested: 'legacy', expected: 'legacy' },
  ];
  for (const mode of [MODERN, MODERN_LIGHT, WRT6, WRT6_DARK]) {
    for (const gate of LOGIN_SUPPORT_GATES) {
      cases.push({
        ...base,
        name: `${mode}: ${gate}=true`,
        requested: mode,
        flags: [gate],
        expected: 'legacy',
      });
    }
    for (const coBrand of ['1', '2', '3']) {
      cases.push({
        ...base,
        name: `${mode}: CoBrand=${coBrand}`,
        requested: mode,
        coBrand,
        expected: 'legacy',
      });
    }
    cases.push({
      ...base,
      name: `${mode}: territory_code=GD/01`,
      requested: mode,
      territory: 'GD/01',
      expected: 'legacy',
    });
    cases.push({
      ...base,
      name: `${mode}: territory_code=GD'/01`,
      requested: mode,
      territory: "GD'/01",
      expected: 'legacy',
    });
    cases.push({
      ...base,
      name: `${mode}: parent.webWrapper=true`,
      requested: mode,
      webWrapper: true,
      expected: 'legacy',
    });
    cases.push({
      ...base,
      name: `${mode}: parent.webWrapper throws`,
      requested: mode,
      webWrapper: 'throw',
      expected: 'legacy',
    });
  }
  return cases;
}

function evaluateLoginCases(block) {
  const cases = loginCases();
  const failures = [];
  for (const testCase of cases) {
    failures.push(...checkLoginCase(block, testCase));
  }
  return { count: cases.length, failures };
}

function runLoginMatrix(block) {
  const evaluated = evaluateLoginCases(block);
  for (const failure of evaluated.failures) {
    fail(`login ${failure}`);
  }
  if (evaluated.failures.length > 0) {
    return null;
  }

  const mutations = [
    [
      'drop !isSupport("rog")',
      (source) => source.replace('!isSupport("rog")', 'isSupport("rog")'),
      'modern: rog=true',
    ],
    [
      'invert !coBrand',
      (source) => source.replace('!coBrand', 'coBrand'),
      'modern: CoBrand=1',
    ],
    [
      'invert !gundam',
      (source) => source.replace('!gundam', 'gundam'),
      'modern: territory_code=GD/01',
    ],
    [
      'invert parent.webWrapper check',
      (source) => source.replace('if(parent.webWrapper)', 'if(!parent.webWrapper)'),
      'modern: parent.webWrapper=true',
    ],
    [
      'force the dark variant',
      (source) => source.replace(
        'requestedDark ? "dark" : "light"',
        '"dark"',
      ),
      'modern-light: all support keys false, no CoBrand, non-GD territory',
    ],
  ];
  let caught = 0;
  for (const [name, mutate, expectedCase] of mutations) {
    const mutated = mutate(block);
    if (mutated === block) {
      fail(`login mutation ${name} did not change the gate block`);
      continue;
    }
    const result = evaluateLoginCases(mutated);
    const expectedFailure = result.failures.some((failure) =>
      failure.startsWith(`${expectedCase}:`),
    );
    if (!expectedFailure) {
      fail(
        `login mutation ${name} did not fail expected case ` +
          `${JSON.stringify(expectedCase)}`,
      );
      continue;
    }
    caught += 1;
  }
  if (caught !== mutations.length) {
    return null;
  }
  return { count: evaluated.count, mutations: mutations.length };
}

function requestedMatches(value, requested) {
  return (
    typeof value === 'boolean' &&
    value ===
      (requested === MODERN ||
        requested === MODERN_LIGHT ||
        requested === WRT6 ||
        requested === WRT6_DARK)
  );
}

/* "modern" and "modern-light" are retired selectable values; they resolve to
 * the matching Asuswrt 6 mode so existing installs keep their light/dark look. */
function resolvedMode(requested) {
  if (requested === MODERN) return WRT6_DARK;
  if (requested === MODERN_LIGHT) return WRT6;
  if (requested === WRT6 || requested === WRT6_DARK) return requested;
  return null;
}

function checkCase(block, config) {
  const label =
    `${config.supported ? 'supported' : `unsupported(${config.gate})`} ` +
    `requested=${JSON.stringify(config.requested)} readyState=${config.readyState}`;
  const modernRequested =
    config.requested === MODERN ||
    config.requested === MODERN_LIGHT ||
    config.requested === WRT6 ||
    config.requested === WRT6_DARK;
  const expectedMode = config.supported && modernRequested ? MODERN : 'legacy';
  const expectedResolved = resolvedMode(config.requested);
  const expectedVariant =
    expectedResolved === WRT6_DARK ? 'dark' : 'light';
  const expectedSkin = config.supported && expectedResolved ? 'wrt6' : null;
  const expectedRequestedMode = expectedResolved;
  const expectedHrefs =
    expectedResolved === WRT6
      ? MODERN_WRT6_HREFS
      : expectedResolved === WRT6_DARK
        ? MODERN_WRT6_DARK_HREFS
        : expectedVariant === 'light'
          ? MODERN_LIGHT_HREFS
          : MODERN_HREFS;
  const problems = [];

  let result;
  try {
    result = runBlock(block, config);
  } catch (error) {
    fail(`${label}: block threw ${error && error.stack ? error.stack.split('\n')[0] : error}`);
    return false;
  }

  const theme = result.theme;
  if (!theme || typeof theme !== 'object') {
    problems.push('window.webuiTheme is not an object');
  } else {
    for (const key of [
      'mode',
      'supported',
      'requested',
      'requestedMode',
      'variant',
      'skin',
    ]) {
      if (!(key in theme)) {
        problems.push(`window.webuiTheme.${key} is missing`);
      }
    }
    if (theme.mode !== expectedMode) {
      problems.push(`window.webuiTheme.mode=${JSON.stringify(theme.mode)}, expected ${JSON.stringify(expectedMode)}`);
    }
    if (theme.supported !== config.supported) {
      problems.push(`window.webuiTheme.supported=${JSON.stringify(theme.supported)}, expected ${config.supported}`);
    }
    if (!requestedMatches(theme.requested, config.requested)) {
      problems.push(
        `window.webuiTheme.requested=${JSON.stringify(theme.requested)} must be the boolean ` +
          `${modernRequested} (the _webuiThemeRequestedModern/_webuiThemeRequestedLight value), ` +
          'not a string or the effective mode',
      );
    }
    if (theme.requestedMode !== expectedRequestedMode) {
      problems.push(
        `window.webuiTheme.requestedMode=${JSON.stringify(theme.requestedMode)}, ` +
          `expected ${JSON.stringify(expectedRequestedMode)}`,
      );
    }
    if (theme.variant !== expectedVariant) {
      problems.push(
        `window.webuiTheme.variant=${JSON.stringify(theme.variant)}, ` +
          `expected ${JSON.stringify(expectedVariant)}`,
      );
    }
    if (theme.skin !== expectedSkin) {
      problems.push(
        `window.webuiTheme.skin=${JSON.stringify(theme.skin)}, ` +
          `expected ${JSON.stringify(expectedSkin)}`,
      );
    }
  }

  const themeAttributes = result.attributes
    .filter(([name]) => name === 'data-webui-theme')
    .map(([, value]) => value);
  if (themeAttributes.length === 0) {
    problems.push('data-webui-theme was not set on document.documentElement');
  } else if (themeAttributes.some((value) => value !== expectedMode)) {
    problems.push(`data-webui-theme=${JSON.stringify(themeAttributes)}, expected ${JSON.stringify(expectedMode)}`);
  }

  const variantAttributes = result.attributes
    .filter(([name]) => name === 'data-webui-variant')
    .map(([, value]) => value);
  if (expectedMode === MODERN) {
    if (variantAttributes.length !== 1) {
      problems.push(
        `data-webui-variant was set ${variantAttributes.length} times, expected once`,
      );
    } else if (variantAttributes[0] !== expectedVariant) {
      problems.push(
        `data-webui-variant=${JSON.stringify(variantAttributes[0])}, ` +
          `expected ${JSON.stringify(expectedVariant)}`,
      );
    }
  } else if (variantAttributes.length > 0) {
    problems.push(
      `legacy mode set data-webui-variant=${JSON.stringify(variantAttributes)}`,
    );
  }

  const skinAttributes = result.attributes
    .filter(([name]) => name === 'data-webui-skin')
    .map(([, value]) => value);
  if (expectedSkin) {
    if (skinAttributes.length !== 1) {
      problems.push(
        `data-webui-skin was set ${skinAttributes.length} times, expected once`,
      );
    } else if (skinAttributes[0] !== expectedSkin) {
      problems.push(
        `data-webui-skin=${JSON.stringify(skinAttributes[0])}, ` +
          `expected ${JSON.stringify(expectedSkin)}`,
      );
    }
  } else if (skinAttributes.length > 0) {
    problems.push(
      `non-wrt6 mode set data-webui-skin=${JSON.stringify(skinAttributes)}`,
    );
  }

  const writtenHrefs = hrefsFromWrites(result.written);
  const appendedHrefs = hrefsFromAppends(result.appended);

  if (expectedMode === MODERN) {
    const primary = config.readyState === 'loading' ? writtenHrefs : appendedHrefs;
    const secondary = config.readyState === 'loading' ? appendedHrefs : writtenHrefs;
    const primaryName = config.readyState === 'loading' ? 'document.write' : 'head.appendChild';
    const secondaryName = config.readyState === 'loading' ? 'head.appendChild' : 'document.write';
    if (secondary.length > 0) {
      problems.push(`${secondaryName} was used while ${primaryName} was expected`);
    }
    if (!arraysEqual(primary, expectedHrefs)) {
      problems.push(
        `${primaryName} hrefs ${JSON.stringify(primary)} != expected ${JSON.stringify(expectedHrefs)}`,
      );
    }
    for (const href of primary) {
      if (href.includes('?v=')) {
        problems.push(`cache-busted href ${JSON.stringify(href)} (no ?v= allowed)`);
      }
    }
  } else if (writtenHrefs.length > 0 || appendedHrefs.length > 0) {
    problems.push(
      `legacy mode injected links: ${JSON.stringify([...writtenHrefs, ...appendedHrefs])}`,
    );
  }

  for (const problem of problems) {
    fail(`${label}: ${problem}`);
  }
  return problems.length === 0;
}

function main() {
  const source = readFileSync(statePath, 'utf8');
  const start = source.indexOf(START);
  const end = source.indexOf(END);
  if (start < 0 || end < 0 || end < start) {
    fail(`missing ${START} / ${END} block in ${statePath} (expected before T4)`);
    process.exit(1);
  }
  const block = source.slice(start + START.length, end);

  try {
    new vm.Script(block, { filename: 'state.js (WEBUI_THEME block)' });
  } catch (error) {
    fail(`theme block has a syntax error: ${error.message}`);
    process.exit(1);
  }

  const cases = [];

  // Supported (non-branded) builds: every request value, both injection paths.
  cases.push(makeCase(null, 'legacy', 'loading'));
  cases.push(makeCase(null, 'legacy', 'complete'));
  cases.push(makeCase(null, MODERN, 'loading'));
  cases.push(makeCase(null, MODERN, 'complete'));
  cases.push(makeCase(null, MODERN_LIGHT, 'loading'));
  cases.push(makeCase(null, MODERN_LIGHT, 'complete'));
  cases.push(makeCase(null, WRT6, 'loading'));
  cases.push(makeCase(null, WRT6, 'complete'));
  cases.push(makeCase(null, WRT6_DARK, 'loading'));
  cases.push(makeCase(null, WRT6_DARK, 'complete'));
  cases.push(makeCase(null, '', 'loading'));
  cases.push(makeCase(null, 'MODERN', 'loading'));
  cases.push(makeCase(null, 'bogus', 'complete'));

  // Branded / wrapper builds must always fall back to legacy, whatever is stored.
  for (const gate of GATES) {
    for (const requested of [
      'legacy',
      MODERN,
      MODERN_LIGHT,
      WRT6,
      WRT6_DARK,
      '',
      'MODERN',
      'bogus',
    ]) {
      cases.push(makeCase(gate, requested, 'loading'));
    }
  }
  cases.push(makeCase('rog', MODERN, 'complete'));
  cases.push(makeCase('rog', MODERN_LIGHT, 'complete'));
  cases.push(makeCase('rog', WRT6, 'complete'));
  cases.push(makeCase('rog', WRT6_DARK, 'complete'));

  let passed = 0;
  for (const testCase of cases) {
    if (checkCase(block, testCase)) {
      passed += 1;
    }
  }

  if (passed !== cases.length) {
    fail(`${cases.length - passed} of ${cases.length} cases failed`);
    process.exit(1);
  }

  const loginSource = readFileSync(loginPath, 'utf8');
  const loginStart = loginSource.indexOf(LOGIN_START);
  const loginEnd = loginSource.indexOf(LOGIN_END);
  if (loginStart < 0 || loginEnd < 0 || loginEnd < loginStart) {
    fail(`missing ${LOGIN_START} / ${LOGIN_END} block in ${loginPath}`);
    process.exit(1);
  }
  const loginBlock = loginSource.slice(loginStart, loginEnd);
  try {
    new vm.Script(
      replaceLoginAspTags(loginBlock, {
        requested: MODERN,
        coBrand: '',
        territory: 'US/01',
      }),
      { filename: 'Main_Login.asp (WEBUI_THEME_LOGIN block)' },
    );
  } catch (error) {
    fail(`login gate has a syntax error: ${error.message}`);
    process.exit(1);
  }

  const loginSummary = runLoginMatrix(loginBlock);
  if (!loginSummary) {
    process.exit(1);
  }

  console.log(
    `PASS matrix: ${cases.length} state cases (gating, legacy/wrt6/wrt6-dark, retired ` +
      'modern/modern-light aliases resolved to Asuswrt 6 Black/Asuswrt 6, invalid ' +
      'requests, boolean requested + mapped requestedMode, variant + skin attributes, ' +
      'link order, document.write + head.appendChild paths, no ?v=, branded no variant); ' +
      `${loginSummary.count} login cases (Asuswrt 6/Black, retired dark/light aliases, ` +
      'legacy, six build gates, CoBrand 1/2/3, GD/01 and GD\'/01, webWrapper true/throw, ' +
      'two/three Asuswrt links, one dark link); ' +
      `${loginSummary.mutations} mutation self-tests`,
  );
}

main();
